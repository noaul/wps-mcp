"""Admin console: API keys, OAuth clients, per-credential permissions, WPS
re-authorization and audit log.

Auth: gateway password -> HMAC-signed session cookie (HttpOnly, SameSite=Strict,
path=/admin) + per-session CSRF token required on every mutating API call.
Session MACs are bound to the current password, so changing it signs out every
other admin session.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import html
import json
import logging
import re
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from . import __version__
from urllib.parse import urlparse

from .access import CAPABILITIES, ALWAYS_ALLOWED, AccessError, AccessStore
from .auth import DEFAULT_REDIRECTS
from .idp import SCOPE
from .audit import AuditLog
from .idp import MIN_PASSWORD, PasswordIdP, _page, derive
from .kdocs import KdocsClient, KdocsError

logger = logging.getLogger(__name__)

COOKIE = "wpsmcp_admin"
SESSION_TTL = 8 * 3600
LOGIN_TIMEOUT_MS = 300_000
_URL_RE = re.compile(r"https://\S+auth-guide\S*")
_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "img-src 'self' data:; connect-src 'self'; form-action 'self'; "
                               "frame-ancestors 'none'; base-uri 'none'",
}


@dataclass
class _LoginJob:
    started: float = field(default_factory=time.time)
    url: str | None = None
    done: bool = False
    ok: bool = False
    output: list[str] = field(default_factory=list)
    task: asyncio.Task | None = None

    def public(self) -> dict:
        return {"started": int(self.started), "url": self.url, "done": self.done, "ok": self.ok,
                "message": " / ".join(self.output[-3:])}


def _asset(name: str) -> str:
    return resources.files("wps_mcp").joinpath("console", name).read_text(encoding="utf-8")


def _asset_version() -> str:
    """Content hash appended to asset URLs so CDN/browser caches bust on deploy."""
    digest = hashlib.sha256()
    for name in ("app.js", "app.css"):
        digest.update(_asset(name).encode())
    return digest.hexdigest()[:12]


def _index_html() -> str:
    version = _asset_version()
    return (_asset("index.html")
            .replace("/admin/assets/app.css", f"/admin/assets/app.css?v={version}")
            .replace("/admin/assets/app.js", f"/admin/assets/app.js?v={version}"))


class AdminPortal:
    def __init__(self, *, idp: PasswordIdP, client: KdocsClient, store: AccessStore, audit: AuditLog,
                 public_base_url: str, signing_secret: str, token_file: Path, env_token_set: bool,
                 env_key_names: list[str], global_policy: dict, mcp_path: str = "/mcp",
                 sse_path: str | None = "/sse", oauth_enabled: bool = True, proxy=None):
        self.idp = idp
        self.client = client
        self.store = store
        self.audit = audit
        self.base = public_base_url.rstrip("/")
        self.secure_cookie = self.base.startswith("https://")
        self._key = derive(signing_secret, "admin-session").encode()
        self.token_file = token_file
        self.env_token_set = env_token_set
        self.env_key_names = env_key_names
        self.global_policy = global_policy
        self.mcp_url = self.base + mcp_path
        self.sse_url = self.base + sse_path if sse_path else None
        self.oauth_enabled = oauth_enabled
        self.proxy = proxy
        self.job: _LoginJob | None = None
        self._health: dict[str, Any] = {}

    def routes(self) -> list[Route]:
        api = "/admin/api"
        return [
            Route("/admin", self.index, methods=["GET", "POST"]),
            Route("/admin/logout", self.logout, methods=["POST"]),
            Route("/admin/assets/{name}", self.asset, methods=["GET"]),
            Route(f"{api}/session", self.api(self.session_info, mutate=False), methods=["GET"]),
            Route(f"{api}/overview", self.api(self.overview, mutate=False), methods=["GET"]),
            Route(f"{api}/credentials", self.api(self.credentials, mutate=False), methods=["GET"]),
            Route(f"{api}/keys", self.api(self.create_key), methods=["POST"]),
            Route(f"{api}/keys/{{key_id}}", self.api(self.key_item), methods=["PATCH", "DELETE"]),
            Route(f"{api}/keys/{{key_id}}/rotate", self.api(self.rotate_key), methods=["POST"]),
            Route(f"{api}/oauth", self.api(self.oauth_item), methods=["POST", "PATCH", "DELETE"]),
            Route(f"{api}/oauth/rotate", self.api(self.rotate_oauth), methods=["POST"]),
            Route(f"{api}/defaults", self.api(self.defaults), methods=["PUT"]),
            Route(f"{api}/folders", self.api(self.folders, mutate=False), methods=["GET"]),
            Route(f"{api}/audit", self.api(self.audit_log, mutate=False), methods=["GET"]),
            Route(f"{api}/wps-login", self.api(self.wps_login), methods=["GET", "POST"]),
            Route(f"{api}/password", self.api(self.change_password), methods=["POST"]),
        ]

    # -- session ----------------------------------------------------------------
    def _sign(self, payload: str) -> str:
        message = f"{self.idp.password_epoch}|{payload}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def _new_session(self) -> str:
        payload = f"{int(time.time())}.{secrets.token_hex(8)}"
        return f"{payload}.{self._sign(payload)}"

    def _session(self, request: Request) -> str | None:
        value = request.cookies.get(COOKIE, "")
        payload, _, mac = value.rpartition(".")
        ts = payload.split(".", 1)[0]
        if not ts.isdigit() or time.time() - int(ts) > SESSION_TTL:
            return None
        return value if hmac.compare_digest(self._sign(payload), mac) else None

    def _csrf(self, session: str) -> str:
        return self._sign("csrf|" + session)

    def _same_origin(self, request: Request) -> bool:
        origin = request.headers.get("origin")
        return origin is None or origin.rstrip("/") == self.base

    def api(self, handler, mutate: bool = True):
        async def endpoint(request: Request) -> Response:
            session = self._session(request)
            if session is None:
                return JSONResponse({"error": "未登录或会话已过期"}, status_code=401, headers=_SECURITY_HEADERS)
            is_mutation = request.method not in ("GET", "HEAD")
            if is_mutation:
                if not self._same_origin(request) or not hmac.compare_digest(
                    request.headers.get("x-csrf-token", ""), self._csrf(session)
                ):
                    return JSONResponse({"error": "CSRF 校验失败，请刷新页面"}, status_code=403, headers=_SECURITY_HEADERS)
            try:
                body = await request.json() if is_mutation and request.headers.get("content-length", "0") != "0" else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                return JSONResponse({"error": "请求体不是合法 JSON"}, status_code=400, headers=_SECURITY_HEADERS)
            if not isinstance(body, dict):
                return JSONResponse({"error": "请求体必须是对象"}, status_code=400, headers=_SECURITY_HEADERS)
            try:
                result = await handler(request, body, session)
            except (AccessError, ValueError) as exc:
                return JSONResponse({"error": str(exc)}, status_code=400, headers=_SECURITY_HEADERS)
            except KdocsError as exc:
                return JSONResponse({"error": str(exc)}, status_code=502, headers=_SECURITY_HEADERS)
            if isinstance(result, Response):
                return result
            return JSONResponse(result, headers=_SECURITY_HEADERS)

        return endpoint

    def _log(self, action: str, details: dict[str, Any], ok: bool = True) -> None:
        self.audit.record(caller="admin", tool=f"admin.{action}", params=details, ok=ok)

    # -- pages --------------------------------------------------------------------
    async def index(self, request: Request) -> Response:
        if request.method == "POST":
            return await self._login(request)
        if self._session(request) is None:
            return HTMLResponse(_login_form(), headers=_SECURITY_HEADERS)
        return HTMLResponse(_index_html(), headers=_SECURITY_HEADERS)

    async def asset(self, request: Request) -> Response:
        name = request.path_params["name"]
        types = {"app.js": "text/javascript; charset=utf-8", "app.css": "text/css; charset=utf-8"}
        if name not in types:
            return Response(status_code=404)
        # URLs carry ?v=<content hash>, so a versioned asset can be cached long-term.
        cache = "public, max-age=31536000, immutable" if request.query_params.get("v") else "no-cache"
        return Response(_asset(name), media_type=types[name], headers={"Cache-Control": cache})

    async def _login(self, request: Request) -> Response:
        if not self._same_origin(request):
            return HTMLResponse(_page("<p>请求来源无效</p>"), status_code=403)
        ip = request.client.host if request.client else "?"
        throttle = self.idp._throttle
        if throttle.blocked(ip):
            return HTMLResponse(_page("<p>登录失败次数过多，请稍后再试。</p>"), status_code=429)
        form = await request.form()
        if not self.idp._check_password(str(form.get("password", ""))):
            throttle.fail(ip)
            self._log("login", {"ip": ip}, ok=False)
            return HTMLResponse(_login_form("密码错误"), status_code=401, headers=_SECURITY_HEADERS)
        throttle.reset(ip)
        self._log("login", {"ip": ip})
        resp = RedirectResponse("/admin", status_code=303)
        self._set_session(resp, self._new_session())
        return resp

    def _set_session(self, resp: Response, session: str) -> None:
        resp.set_cookie(COOKIE, session, max_age=SESSION_TTL, httponly=True,
                        secure=self.secure_cookie, samesite="strict", path="/admin")

    async def logout(self, request: Request) -> Response:
        resp = RedirectResponse("/admin", status_code=303)
        resp.delete_cookie(COOKIE, path="/admin")
        return resp

    # -- API handlers -----------------------------------------------------------------
    async def session_info(self, request, body, session):
        ts = int(session.split(".", 1)[0])
        return {"csrf": self._csrf(session), "expires_at": ts + SESSION_TTL}

    async def overview(self, request, body, session):
        rc, out, err = await self.client.run_raw("auth", "status", timeout=15)
        try:
            status = json.loads(out)
        except json.JSONDecodeError:
            status = {"raw": (out or err)[:300]}
        status.pop("token", None)
        if isinstance(status.get("keychain"), dict):
            status["keychain"].pop("token", None)
        if request.query_params.get("check") == "1" or time.time() - self._health.get("at", 0) > 300:
            try:
                await self.client.call("drive.list_latest_items", {"page_size": 1}, timeout_ms=15_000)
                self._health = {"at": time.time(), "ok": True, "error": None}
            except KdocsError as exc:
                self._health = {"at": time.time(), "ok": False, "error": f"[{exc.code}] {exc.message}"}
        snap = self.store.snapshot()
        return {
            "version": __version__,
            "mcp_url": self.mcp_url,
            "sse_url": self.sse_url,
            "oauth_enabled": self.oauth_enabled,
            "token_source": self.client.token_source,
            "env_token_set": self.env_token_set,
            "auth_status": status,
            "kdocs": {"ok": self._health.get("ok"), "error": self._health.get("error"), "checked_at": int(self._health.get("at", 0))},
            "wps_login": self.job.public() if self.job else None,
            "password": self._password_info(),
            "counts": {
                "keys": len(snap["keys"]), "keys_enabled": sum(1 for k in snap["keys"] if k.get("enabled")),
                "oauth": len(snap["oauth_clients"]),
                "oauth_enabled": sum(1 for c in snap["oauth_clients"].values() if c.get("enabled")),
                "env_keys": len(self.env_key_names),
            },
            "global_policy": self.global_policy,
            "capabilities": [{"id": cid, "label": label, "description": desc, "tools": tools}
                             for cid, (label, desc, tools) in CAPABILITIES.items()],
            "always_allowed": sorted(ALWAYS_ALLOWED),
            "oauth": {"issuer": self.base + "/", "authorize": self.base + "/authorize",
                      "token": self.base + "/token", "register": self.base + "/register",
                      "scope": SCOPE, "default_redirects": DEFAULT_REDIRECTS},
        }

    def _password_info(self) -> dict:
        path = self.idp.password_file
        try:
            changed_at = int(path.stat().st_mtime) if path else None
        except FileNotFoundError:
            changed_at = None
        return {"source": "console" if changed_at else "env", "changed_at": changed_at,
                "min_length": MIN_PASSWORD}

    async def change_password(self, request, body, session):
        ip = request.client.host if request.client else "?"
        throttle = self.idp._throttle
        if throttle.blocked(ip):
            raise ValueError("失败次数过多，请稍后再试")
        current, new = str(body.get("current", "")), str(body.get("new", ""))
        if not self.idp._check_password(current):
            throttle.fail(ip)
            self._log("password.change", {"ip": ip}, ok=False)
            raise ValueError("当前密码错误")
        throttle.reset(ip)
        self.idp.change_password(current, new)
        self._log("password.change", {"ip": ip})
        # The old session MAC is now invalid; hand this browser a fresh session.
        fresh = self._new_session()
        resp = JSONResponse({"ok": True, "csrf": self._csrf(fresh), "password": self._password_info()},
                            headers=_SECURITY_HEADERS)
        self._set_session(resp, fresh)
        return resp

    async def credentials(self, request, body, session):
        snap = self.store.snapshot()
        keys = [{k: v for k, v in item.items() if k != "sha256"} for item in snap["keys"]]
        oauth = [dict(record, client_id=cid) for cid, record in snap["oauth_clients"].items()]
        oauth.sort(key=lambda r: -(r.get("last_used_at") or 0))
        return {"keys": keys, "oauth": oauth, "defaults": snap["defaults"],
                "env_keys": [{"name": n, "access": "full"} for n in self.env_key_names]}

    async def create_key(self, request, body, session):
        record, token = self.store.create_key(str(body.get("name", "")), body.get("access") or {})
        self._log("key.create", {"name": record["name"], "key_id": record["id"]})
        return {"key": record, "token": token}

    async def key_item(self, request, body, session):
        key_id = request.path_params["key_id"]
        if request.method == "DELETE":
            self.store.delete_key(key_id)
            self._log("key.delete", {"key_id": key_id})
            return {"ok": True}
        record = self.store.update_key(key_id, name=body.get("name"), enabled=body.get("enabled"),
                                       access=body.get("access"))
        self._log("key.update", {"key_id": key_id, "name": record["name"], "enabled": record["enabled"],
                                 "changes": sorted(k for k in ("name", "enabled", "access") if body.get(k) is not None)})
        return {"key": record}

    async def rotate_key(self, request, body, session):
        record, token = self.store.rotate_key(request.path_params["key_id"])
        self._log("key.rotate", {"key_id": record["id"], "name": record["name"]})
        return {"key": record, "token": token}

    async def oauth_item(self, request, body, session):
        client_id = str(body.get("client_id", ""))
        if request.method == "POST":
            return await self._create_oauth(body)
        if request.method == "DELETE":
            record = self.store.oauth_record(client_id)
            # Persist revocation before awaiting proxy cleanup. Active sessions
            # and token requests must stop even if cleanup is interrupted.
            self.store.delete_oauth(client_id)
            if self.proxy is not None:
                await self.proxy.delete_client(client_id)
            self._log("oauth.delete", {"client_id": client_id[:200], "name": record.get("name")})
            return {"ok": True}
        redirect_uris = None
        if body.get("redirect_uris") is not None:
            current = self.store.oauth_record(client_id)
            if not current.get("managed"):
                raise AccessError("只有预创建的凭据可以修改回调 URL")
            redirect_uris = _redirects(body["redirect_uris"])
            await self.proxy.update_managed_client(client_id, redirect_uris=redirect_uris)
        record = self.store.update_oauth(client_id, name=body.get("name"), enabled=body.get("enabled"),
                                         access=body.get("access"), redirect_uris=redirect_uris)
        changes = sorted(k for k in ("name", "enabled", "access", "redirect_uris") if body.get(k) is not None)
        self._log("oauth.update", {"client_id": client_id[:200], "name": record["name"],
                                   "enabled": record["enabled"], "changes": changes})
        return {"client": record}

    async def _create_oauth(self, body):
        if self.proxy is None:
            raise AccessError("网关未开启 OAuth")
        provider = body.get("provider")
        if provider not in DEFAULT_REDIRECTS:
            raise AccessError("provider 只能是 " + "、".join(DEFAULT_REDIRECTS))
        redirect_uris = _redirects(body.get("redirect_uris") or DEFAULT_REDIRECTS[provider])
        client_id = f"{provider}-wps-{secrets.token_hex(3)}"
        secret = secrets.token_urlsafe(32)
        record = self.store.create_managed_oauth(client_id, provider=provider, name=str(body.get("name", "")),
                                                 redirect_uris=redirect_uris, access=body.get("access"))
        await self.proxy.put_managed_client(client_id, secret, redirect_uris, record["name"])
        self._log("oauth.create", {"client_id": client_id, "name": record["name"]})
        return {"client": record, "client_secret": secret}

    async def rotate_oauth(self, request, body, session):
        client_id = str(body.get("client_id", ""))
        record = self.store.oauth_record(client_id)
        if not record.get("managed") or self.proxy is None:
            raise AccessError("自动注册的客户端没有 Client Secret")
        secret = secrets.token_urlsafe(32)
        await self.proxy.update_managed_client(client_id, secret=secret)
        record = self.store.update_oauth(client_id, rotated=True)
        self._log("oauth.rotate", {"client_id": client_id, "name": record["name"]})
        return {"client": record, "client_secret": secret}

    async def defaults(self, request, body, session):
        result = self.store.set_defaults(oauth_access=body.get("oauth_access"), oauth_enabled=body.get("oauth_enabled"))
        self._log("defaults.update", {"enabled": bool(result.get("oauth_enabled")), "changes": sorted(k for k in ("oauth_access", "oauth_enabled") if body.get(k) is not None)})
        return {"defaults": result}

    async def folders(self, request, body, session):
        parent = request.query_params.get("parent") or ""
        params: dict[str, Any] = {"page_size": 200, "filter_type": "folder", "order_by": "fname", "order": "asc"}
        if parent and parent != "0":
            res = await self.client.call("drive.list_files", {"parent_id": parent, **params})
        else:
            res = await self.client.call("drive.list_my_files", params)
        data = res.data or {}
        items = data.get("items") or data.get("files") or data.get("list") or [] if isinstance(data, dict) else []
        folders = [{"id": str(i.get("id")), "name": i.get("name", "")} for i in items
                   if isinstance(i, dict) and i.get("type", "folder") == "folder"]
        info = None
        if parent and parent != "0":
            try:
                meta = (await self.client.call("drive.get_file_info", {"file_id": parent})).data or {}
                meta = meta.get("file", meta) if isinstance(meta, dict) else {}
                info = {"id": parent, "name": meta.get("name", ""), "parent_id": str(meta.get("parent_id") or "0")}
            except KdocsError:
                info = {"id": parent, "name": "", "parent_id": "0"}
        return {"parent": info, "folders": folders}

    async def audit_log(self, request, body, session):
        limit = min(int(request.query_params.get("limit", "200") or 200), 1000)
        lines: deque[str] = deque(maxlen=limit)
        if self.audit.path.exists():
            with self.audit.path.open(encoding="utf-8") as fh:
                for line in fh:
                    lines.append(line)
        entries = []
        for line in reversed(lines):
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return {"entries": entries}

    async def wps_login(self, request, body, session):
        if request.method == "POST" and (self.job is None or self.job.done):
            self.job = _LoginJob()
            self.job.task = asyncio.create_task(self._run_login(self.job))
            self._log("wps.reauthorize", {})
            for _ in range(50):
                if self.job.url or self.job.done:
                    break
                await asyncio.sleep(0.1)
        return {"job": self.job.public() if self.job else None}

    async def _run_login(self, job: _LoginJob) -> None:
        env = {k: v for k, v in self.client.subprocess_env().items() if k != "KINGSOFT_DOCS_TOKEN"}
        try:
            proc = await asyncio.create_subprocess_exec(
                self.client._cli, "auth", "login", "--oauth-timeout", str(LOGIN_TIMEOUT_MS),
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, env=env,
            )
            assert proc.stdout is not None
            async for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").strip()
                if not line or set(line) <= {"="}:
                    continue
                match = _URL_RE.search(line)
                if match and not job.url:
                    job.url = match.group(0)
                    continue
                job.output.append(line[:300])
            job.ok = (await proc.wait()) == 0
        except Exception as exc:  # surfaced in the console
            logger.exception("kdocs auth login failed")
            job.output.append(str(exc))
        finally:
            job.done = True
        if job.ok:
            # A freshly authorized CLI store should win over a stale pasted token.
            try:
                self.token_file.unlink()
            except FileNotFoundError:
                pass
            self._health = {}
            logger.info("WPS re-authorization completed via admin console")


def _redirects(value) -> list[str]:
    items = value.split() if isinstance(value, str) else list(value or [])
    out: list[str] = []
    for item in items:
        uri = str(item).strip()
        if not uri:
            continue
        parsed = urlparse(uri)
        local = parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")
        if not (parsed.scheme == "https" or local) or not parsed.netloc or parsed.fragment:
            raise AccessError(f"回调 URL 无效：{uri}（必须是 https）")
        if uri not in out:
            out.append(uri)
    if not out or len(out) > 5:
        raise AccessError("请填写 1–5 个回调 URL")
    return out


_BRAND_SVG = (
    "<svg viewBox='0 0 24 24' fill='none' aria-hidden='true'>"
    "<path d='M7 4.5h6.8L18.5 9.2v10.3a1.5 1.5 0 0 1-1.5 1.5H7a1.5 1.5 0 0 1-1.5-1.5V6A1.5 1.5 0 0 1 7 4.5z' "
    "stroke='currentColor' stroke-width='2' stroke-linejoin='round'/>"
    "<path d='M13.5 4.5V9.5h5M8.5 13.5h7M8.5 17h4.5' stroke='currentColor' stroke-width='2' "
    "stroke-linecap='round' stroke-linejoin='round'/>"
    "</svg>"
)


def _login_form(error: str | None = None) -> str:
    err = f"<div class='callout error' role='alert'>{html.escape(error)}</div>" if error else ""
    return (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<meta name='color-scheme' content='light dark'>"
        "<title>登录 · WPS MCP 管理台</title><link rel='stylesheet' href='/admin/assets/app.css?v=" + _asset_version() + "'></head>"
        "<body class='login-page'><form class='login-card' method='post' action='/admin'>"
        "<div class='login-brand'><span class='app-logo-mark lg' aria-hidden='true'>" + _BRAND_SVG + "</span><span class='brand-text'>"
        "<strong>WPS 云文档 MCP</strong><span>统一管理控制台</span></span></div>"
        "<h1>登录管理控制台</h1>" + err +
        "<label class='field'><span class='field-label'>网关密码</span>"
        "<input class='input' type='password' name='password' placeholder='输入管理员网关密码' autofocus required autocomplete='current-password'></label>"
        "<button class='btn btn-primary login-submit' type='submit'>进入管理台</button>"
        "<span class='login-hint'>与 ChatGPT、Claude、Gemini 等客户端 OAuth 2.1 免密登录授权使用的网关密码一致</span>"
        "</form><p class='login-footnote'>独立管理控制台 · 仅向已授权管理员开放</p></body></html>"
    )
