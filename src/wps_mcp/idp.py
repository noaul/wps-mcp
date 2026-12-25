"""Minimal single-user password identity provider.

FastMCP's ``OAuthProxy`` speaks full MCP OAuth (DCR, CIMD, PKCE, consent,
token storage) to clients such as ChatGPT, and delegates the actual login to
an upstream authorization server. This module *is* that upstream: one fixed
confidential client (the proxy itself), one owner account, password login.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from fastmcp.server.auth import AccessToken, TokenVerifier

IDP_CLIENT_ID = "wps-mcp-gateway"
IDP_AUDIENCE = "wps-mcp-idp"
SCOPE = "wps"
ACCESS_TTL = 3600
REFRESH_TTL = 30 * 24 * 3600
CODE_TTL = 300
FORM_TTL = 900
MIN_PASSWORD = 10
MAX_PASSWORD = 256

_ph = PasswordHasher()


def derive(secret: str, label: str) -> str:
    return hmac.new(secret.encode(), label.encode(), hashlib.sha256).hexdigest()


@dataclass
class _Code:
    redirect_uri: str
    challenge: str | None
    method: str | None
    expires: float


class _Throttle:
    def __init__(self, max_failures: int, window: int):
        self.max = max_failures
        self.window = window
        self.failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        now = time.time()
        hits = [t for t in self.failures.get(key, []) if now - t < self.window]
        self.failures[key] = hits
        return hits

    def blocked(self, ip: str) -> bool:
        return len(self._recent(ip)) >= self.max or len(self._recent("*")) >= self.max * 4

    def fail(self, ip: str) -> None:
        for key in (ip, "*"):
            self._recent(key).append(time.time())

    def reset(self, ip: str) -> None:
        self.failures.pop(ip, None)


class PasswordIdP:
    def __init__(
        self,
        *,
        public_base_url: str,
        signing_secret: str,
        password_hash: str | None,
        password_file: Path | None = None,
        callback_path: str = "/auth/callback",
        max_failures: int = 5,
        lockout_seconds: int = 900,
    ):
        self.public_base_url = public_base_url.rstrip("/")
        self.callback_url = self.public_base_url + callback_path
        self._jwt_key = derive(signing_secret, "idp-jwt")
        self._form_key = derive(signing_secret, "idp-form").encode()
        self.client_secret = derive(signing_secret, "idp-client-secret")
        self._password_hash = password_hash
        self.password_file = password_file
        self._codes: dict[str, _Code] = {}
        self._throttle = _Throttle(max_failures, lockout_seconds)

    # -- URLs used to configure OAuthProxy -----------------------------------
    @property
    def authorization_endpoint(self) -> str:
        return self.public_base_url + "/idp/authorize"

    def routes(self) -> list[Route]:
        return [
            Route("/idp/authorize", self.authorize, methods=["GET", "POST"]),
            Route("/idp/token", self.token, methods=["POST"]),
        ]

    # -- tokens -----------------------------------------------------------------
    def _issue(self) -> dict:
        now = int(time.time())
        common = {"iss": self.public_base_url, "aud": IDP_AUDIENCE, "sub": "owner", "iat": now}
        access = jwt.encode(
            {**common, "typ": "access", "scope": SCOPE, "exp": now + ACCESS_TTL,
             "jti": secrets.token_hex(8)},
            self._jwt_key, algorithm="HS256",
        )
        refresh = jwt.encode(
            {**common, "typ": "refresh", "exp": now + REFRESH_TTL, "jti": secrets.token_hex(16)},
            self._jwt_key, algorithm="HS256",
        )
        return {
            "access_token": access,
            "token_type": "Bearer",
            "expires_in": ACCESS_TTL,
            "refresh_token": refresh,
            "refresh_expires_in": REFRESH_TTL,
            "scope": SCOPE,
        }

    def decode(self, token: str, typ: str) -> dict | None:
        try:
            claims = jwt.decode(
                token, self._jwt_key, algorithms=["HS256"], audience=IDP_AUDIENCE,
                issuer=self.public_base_url,
            )
        except jwt.PyJWTError:
            return None
        return claims if claims.get("typ") == typ else None

    def verifier(self) -> "IdPTokenVerifier":
        return IdPTokenVerifier(self)

    # -- form protection --------------------------------------------------------
    def _form_token(self, ts: int, query: str) -> str:
        mac = hmac.new(self._form_key, f"{ts}|{query}".encode(), hashlib.sha256).hexdigest()
        return f"{ts}.{mac}"

    def _form_token_ok(self, token: str, query: str) -> bool:
        ts_str, _, mac = token.partition(".")
        if not ts_str.isdigit() or time.time() - int(ts_str) > FORM_TTL:
            return False
        return hmac.compare_digest(self._form_token(int(ts_str), query), token)

    # -- handlers -----------------------------------------------------------------
    def _validate_authorize(self, params) -> str | None:
        if params.get("client_id") != IDP_CLIENT_ID:
            return "unknown client"
        if params.get("redirect_uri") != self.callback_url:
            return "redirect_uri mismatch"
        if params.get("response_type") != "code":
            return "unsupported response_type"
        if params.get("code_challenge") and params.get("code_challenge_method", "S256") != "S256":
            return "only S256 PKCE is supported"
        return None

    async def authorize(self, request: Request) -> Response:
        if request.method == "GET":
            params = request.query_params
            error = self._validate_authorize(params)
            if error:
                return HTMLResponse(_page(f"<p>授权请求无效：{html.escape(error)}</p>"), status_code=400)
            query = str(request.url.query)
            return HTMLResponse(_login_page(query, self._form_token(int(time.time()), query)))

        form = await request.form()
        query = str(form.get("q", ""))

        params = dict(parse_qsl(query))
        error = self._validate_authorize(params)
        if error or not self._form_token_ok(str(form.get("t", "")), query):
            return HTMLResponse(_page("<p>登录表单已过期，请回到客户端重新发起连接。</p>"), status_code=400)

        ip = request.client.host if request.client else "?"
        if self._throttle.blocked(ip):
            return HTMLResponse(_page("<p>登录失败次数过多，请稍后再试。</p>"), status_code=429)
        if not self._check_password(str(form.get("password", ""))):
            self._throttle.fail(ip)
            return HTMLResponse(
                _login_page(query, self._form_token(int(time.time()), query), error="密码错误"),
                status_code=401,
            )
        self._throttle.reset(ip)

        self._purge_codes()
        code = secrets.token_urlsafe(32)
        self._codes[code] = _Code(
            redirect_uri=params["redirect_uri"],
            challenge=params.get("code_challenge"),
            method=params.get("code_challenge_method"),
            expires=time.time() + CODE_TTL,
        )
        out = {"code": code}
        if params.get("state"):
            out["state"] = params["state"]
        # Chromium applies the submitting document's form-action CSP to the
        # entire HTTP redirect chain, including the proxy's final external
        # client callback. Commit a document first so the callback is a fresh
        # navigation, while password forms remain restricted to this origin.
        callback = f"{params['redirect_uri']}?{urlencode(out)}"
        return HTMLResponse(
            _page(
                "<h1>登录成功</h1><p>正在返回客户端…</p>"
                f"<a class='btn' href='{html.escape(callback, quote=True)}'>继续</a>",
                refresh_url=callback,
            ),
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )

    def _check_password(self, password: str) -> bool:
        if not self._password_hash or not password:
            return False
        try:
            return _ph.verify(self._password_hash, password)
        except (VerificationError, InvalidHashError):
            return False

    @property
    def password_epoch(self) -> str:
        """Changes whenever the password changes; mixed into admin session MACs."""
        return hashlib.sha256((self._password_hash or "").encode()).hexdigest()[:16]

    def change_password(self, current: str, new: str) -> None:
        """Verify the current password, then persist the new hash (overrides .env)."""
        if not self._check_password(current):
            raise ValueError("当前密码错误")
        if not MIN_PASSWORD <= len(new) <= MAX_PASSWORD:
            raise ValueError(f"新密码长度需为 {MIN_PASSWORD}–{MAX_PASSWORD} 个字符")
        if new == current:
            raise ValueError("新密码不能与当前密码相同")
        if self.password_file is None:
            raise ValueError("未配置数据目录，无法保存新密码")
        new_hash = hash_password(new)
        self.password_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.password_file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(new_hash + "\n")
        os.replace(tmp, self.password_file)
        self._password_hash = new_hash

    def _purge_codes(self) -> None:
        now = time.time()
        for key in [k for k, v in self._codes.items() if v.expires < now]:
            del self._codes[key]

    def _client_ok(self, request: Request, form) -> bool:
        cid, secret = form.get("client_id"), form.get("client_secret")
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("basic "):
            try:
                cid, _, secret = base64.b64decode(auth[6:]).decode().partition(":")
            except (ValueError, UnicodeDecodeError):
                return False
        return cid == IDP_CLIENT_ID and bool(secret) and hmac.compare_digest(str(secret), self.client_secret)

    async def token(self, request: Request) -> Response:
        form = await request.form()
        if not self._client_ok(request, form):
            return JSONResponse({"error": "invalid_client"}, status_code=401)
        grant = form.get("grant_type")
        if grant == "authorization_code":
            entry = self._codes.pop(str(form.get("code", "")), None)
            if not entry or entry.expires < time.time():
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            if form.get("redirect_uri") and form.get("redirect_uri") != entry.redirect_uri:
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            if entry.challenge:
                verifier = str(form.get("code_verifier", ""))
                digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                if not hmac.compare_digest(digest.rstrip(b"=").decode(), entry.challenge):
                    return JSONResponse({"error": "invalid_grant", "error_description": "PKCE"}, status_code=400)
            return JSONResponse(self._issue(), headers={"Cache-Control": "no-store"})
        if grant == "refresh_token":
            if not self.decode(str(form.get("refresh_token", "")), "refresh"):
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            return JSONResponse(self._issue(), headers={"Cache-Control": "no-store"})
        return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)


class IdPTokenVerifier(TokenVerifier):
    """Validates upstream (IdP) access tokens for OAuthProxy."""

    def __init__(self, idp: PasswordIdP):
        super().__init__(required_scopes=[SCOPE])
        self._idp = idp

    async def verify_token(self, token: str) -> AccessToken | None:
        claims = self._idp.decode(token, "access")
        if not claims:
            return None
        return AccessToken(
            token=token,
            client_id="owner",
            scopes=str(claims.get("scope", "")).split(),
            expires_at=int(claims["exp"]),
            subject="owner",
            claims=claims,
        )


def hash_password(password: str) -> str:
    return _ph.hash(password)


_CSS = (
    ":root{--bg:#f0f4fa;--surface:#ffffff;--subtle:#f7f8fa;--border:rgba(5,5,5,.07);--input-border:#d9dee7;"
    "--text:#141414;--sec:rgba(17,24,39,.68);--muted:rgba(17,24,39,.48);--accent:#1677ff;--accent-hover:#4096ff;"
    "--accent-soft:rgba(22,119,255,.12);--danger:#cf1322;--danger-soft:#fff2f0;--danger-border:#ffccc7;"
    "--shadow:0 16px 40px rgba(17,24,39,.09),0 2px 8px rgba(17,24,39,.04)}"
    "@media (prefers-color-scheme:dark){:root{--bg:#0b0b0e;--surface:#141519;--subtle:#1b1d23;"
    "--border:rgba(255,255,255,.09);--input-border:rgba(255,255,255,.15);--text:rgba(255,255,255,.92);"
    "--sec:rgba(255,255,255,.66);--muted:rgba(255,255,255,.46);--accent:#1677ff;--accent-hover:#4096ff;"
    "--accent-soft:rgba(22,119,255,.2);--danger:#ff7875;"
    "--danger-soft:rgba(255,77,79,.16);--danger-border:rgba(255,120,117,.32);"
    "--shadow:0 20px 48px rgba(0,0,0,.55)}}"
    "*{box-sizing:border-box}"
    "body{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;"
    "justify-content:center;padding:24px 16px;"
    "background:radial-gradient(45vmax 40vmax at 0% 0%,rgba(22,119,255,.22),transparent 68%),"
    "radial-gradient(40vmax 36vmax at 100% 100%,rgba(167,139,250,.2),transparent 68%),var(--bg);"
    "color:var(--text);font:14px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC',"
    "'Hiragino Sans GB','Microsoft YaHei',system-ui,sans-serif;-webkit-font-smoothing:antialiased}"
    ".card{width:min(420px,100%);display:flex;flex-direction:column;gap:15px;padding:30px 28px 26px;"
    "background:var(--surface);border:1px solid var(--border);border-radius:20px;box-shadow:var(--shadow)}"
    ".brand{display:flex;align-items:center;gap:12px;margin-bottom:2px}"
    ".mark{display:inline-flex;align-items:center;justify-content:center;width:38px;height:38px;flex:none;"
    "border-radius:11px;background:linear-gradient(135deg,#4096ff 0%,#1677ff 100%);"
    "box-shadow:0 3px 8px rgba(22,119,255,.32),inset 0 1px 0 rgba(255,255,255,.28)}"
    ".mark svg{width:22px;height:22px}"
    ".brand-meta{display:flex;flex-direction:column;line-height:1.25}"
    ".brand-meta strong{font-size:15px;font-weight:650;color:var(--text)}"
    ".brand-meta span{font-size:12px;color:var(--muted)}"
    "h1{font-size:19px;font-weight:650;letter-spacing:-.02em;margin:0}"
    "p{margin:0;color:var(--sec);font-size:13.5px}"
    "form{display:flex;flex-direction:column;gap:14px}"
    "input{width:100%;height:40px;padding:0 12px;border:1px solid var(--input-border);border-radius:10px;"
    "background:var(--surface);color:var(--text);font:inherit;font-size:14px}"
    "input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}"
    "button,a.btn{display:flex;justify-content:center;align-items:center;height:40px;padding:0 16px;"
    "border:1px solid var(--accent);border-radius:10px;background:var(--accent);color:#fff;"
    "box-shadow:0 4px 12px rgba(22,119,255,.26),inset 0 1px 0 rgba(255,255,255,.18);"
    "font:inherit;font-weight:550;cursor:pointer;text-decoration:none}"
    "button:hover,a.btn:hover{background:var(--accent-hover);border-color:var(--accent-hover)}"
    ".err{padding:10px 12px;border-radius:10px;border:1px solid var(--danger-border);"
    "background:var(--danger-soft);color:var(--danger);font-size:13px}"
    ".hint{padding:10px 12px;border-radius:10px;background:var(--subtle);border:1px solid var(--border);"
    "color:var(--muted);font-size:12.5px}"
)

_BRAND = (
    "<div class='brand'><span class='mark' aria-hidden='true'>"
    "<svg viewBox='0 0 24 24' fill='none'>"
    "<path d='M7 4.5h6.8L18.5 9.2v10.3a1.5 1.5 0 0 1-1.5 1.5H7a1.5 1.5 0 0 1-1.5-1.5V6A1.5 1.5 0 0 1 7 4.5z' "
    "stroke='#ffffff' stroke-width='2' stroke-linejoin='round'/>"
    "<path d='M13.5 4.5V9.5h5M8.5 13.5h7M8.5 17h4.5' stroke='#ffffff' stroke-width='2' "
    "stroke-linecap='round' stroke-linejoin='round'/></svg></span>"
    "<span class='brand-meta'><strong>WPS 云文档 MCP</strong><span>OAuth 2.1 统一授权网关</span></span></div>"
)


def _page(body: str, *, refresh_url: str | None = None) -> str:
    refresh = (
        f"<meta http-equiv='refresh' content='0;url={html.escape(refresh_url, quote=True)}'>"
        if refresh_url else ""
    )
    return (
        "<!doctype html><html lang='zh'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta name='color-scheme' content='light dark'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'\">"
        f"{refresh}"
        f"<title>WPS MCP 网关</title><style>{_CSS}</style></head>"
        f"<body><main class='card'>{_BRAND}{body}</main></body></html>"
    )


def _login_page(query: str, form_token: str, error: str | None = None) -> str:
    err = f"<p class='err' role='alert'>{html.escape(error)}</p>" if error else ""
    return _page(
        "<h1>授权访问金山文档</h1><p>输入网关密码，允许该 MCP 客户端访问你的金山文档。</p>"
        f"{err}<form method='post' action='/idp/authorize'>"
        f"<input type='hidden' name='q' value='{html.escape(query, quote=True)}'>"
        f"<input type='hidden' name='t' value='{html.escape(form_token, quote=True)}'>"
        "<input type='password' name='password' placeholder='网关密码' aria-label='网关密码' "
        "autofocus required autocomplete='current-password'>"
        "<button type='submit'>登录并授权</button></form>"
        "<p class='hint'>授权后可在管理控制台随时停用或调整该客户端的权限。</p>"
    )
