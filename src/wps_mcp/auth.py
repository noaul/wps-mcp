"""Authentication assembly: OAuth (for ChatGPT & other OAuth MCP clients) plus
static API keys (for LobeHub, Codex, Cursor, scripts...)."""

from __future__ import annotations

import base64
import binascii
import contextvars
import hashlib
import hmac
import secrets
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlparse

from pydantic import AnyUrl

from fastmcp.server.auth import AccessToken, AuthProvider, MultiAuth, OAuthProxy, TokenVerifier
from fastmcp.server.auth.oauth_proxy.models import ProxyDCRClient

from .access import AccessStore, ManagedKeyVerifier
from .config import Settings
from .idp import IDP_CLIENT_ID, SCOPE, PasswordIdP, hash_password


class StaticKeyVerifier(TokenVerifier):
    """Accepts API keys whose sha256 digest is configured. Keys are never stored."""

    def __init__(self, digests: dict[str, str], required_scopes: list[str] | None = None):
        super().__init__(required_scopes=required_scopes)
        self._digests = digests

    async def verify_token(self, token: str) -> AccessToken | None:
        digest = hashlib.sha256(token.encode()).hexdigest()
        name = None
        for known, key_name in self._digests.items():
            if hmac.compare_digest(known, digest):
                name = key_name
        if name is None:
            return None
        return AccessToken(token=token, client_id=f"key:{name}", scopes=[SCOPE], subject="owner")


# Set per /token request by TokenAuthSniffer: did the client authenticate with
# HTTP Basic? Pre-created clients accept either client_secret_basic or _post.
_token_basic_auth: contextvars.ContextVar[bool] = contextvars.ContextVar("wps_token_basic", default=False)

PROVIDER_HOSTS = {
    "chatgpt": ("chatgpt.com", "openai.com"),
    "claude": ("claude.ai", "claude.com", "anthropic.com"),
    "gemini": ("gemini.google.com",),
}
DEFAULT_REDIRECTS = {
    "chatgpt": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    "claude": ["https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback"],
    # No verified default: pre-created Gemini clients must supply their callback.
    "gemini": [],
}


def detect_provider(client_id: str, redirect_uris: list[str], name: str | None) -> str:
    hosts = [urlparse(u).hostname or "" for u in [client_id, *redirect_uris]]
    for provider, suffixes in PROVIDER_HOSTS.items():
        if any(h == s or h.endswith("." + s) for h in hosts for s in suffixes):
            return provider
    lowered = (name or "").lower()
    if "chatgpt" in lowered or "openai" in lowered:
        return "chatgpt"
    if "claude" in lowered:
        return "claude"
    if "gemini" in lowered:
        return "gemini"
    return "other"


class TokenAuthSniffer:
    """ASGI middleware for /token:

    - remembers whether the client authenticates with HTTP Basic, so pre-created
      clients accept both client_secret_basic and client_secret_post;
    - copies client_id from the Basic header into the form body when absent
      (RFC 6749 allows that, the MCP SDK's authenticator requires the form field).
    """

    MAX_BODY = 64 * 1024

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if not (scope["type"] == "http" and scope["path"] == "/token" and scope["method"] == "POST"):
            await self.app(scope, receive, send)
            return
        auth = dict(scope["headers"]).get(b"authorization", b"")
        is_basic = auth[:6].lower() == b"basic "
        if is_basic:
            receive = await self._inject_client_id(auth, receive)
        token = _token_basic_auth.set(is_basic)
        try:
            await self.app(scope, receive, send)
        finally:
            _token_basic_auth.reset(token)

    async def _inject_client_id(self, auth: bytes, receive):
        chunks, more = [], True
        size = 0
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return _replay([message])
            chunks.append(message.get("body", b""))
            size += len(chunks[-1])
            more = message.get("more_body", False)
            if size > self.MAX_BODY:
                return _replay([{"type": "http.request", "body": b"".join(chunks), "more_body": more}], receive)
        body = b"".join(chunks)
        try:
            form = parse_qs(body.decode(), keep_blank_values=True)
            if "client_id" not in form:
                user = base64.b64decode(auth[6:].strip()).decode().split(":", 1)[0]
                if user:
                    body += (b"&" if body else b"") + urlencode({"client_id": unquote(user)}).encode()
        except (ValueError, UnicodeDecodeError, binascii.Error):
            pass
        return _replay([{"type": "http.request", "body": body, "more_body": False}])


def _replay(messages, rest=None):
    queue = list(messages)

    async def receive():
        if queue:
            return queue.pop(0)
        if rest is not None:
            return await rest()
        return {"type": "http.disconnect"}

    return receive


class GatewayOAuthProxy(OAuthProxy):
    """OAuthProxy whose validated tokens carry the *MCP client* id (from the
    FastMCP-issued JWT) instead of the upstream IdP's subject, so each
    connected client (ChatGPT, Claude...) gets its own permission policy.
    Also supports pre-created confidential clients managed from /admin."""

    def __init__(self, *args, access_store: AccessStore | None = None, **kwargs):
        self._access_store = access_store
        super().__init__(*args, **kwargs)

    async def get_client(self, client_id: str):  # type: ignore[override]
        if self._access_store is not None and self._access_store.oauth_revoked(client_id):
            return None
        client = await super().get_client(client_id)
        if client is not None and getattr(client, "client_secret", None):
            method = "client_secret_basic" if _token_basic_auth.get() else "client_secret_post"
            if client.token_endpoint_auth_method != method:
                client = client.model_copy(update={"token_endpoint_auth_method": method})
        return client

    async def describe_client(self, client_id: str) -> tuple[str | None, str]:
        """(display name, provider) for a connecting client."""
        client = await super().get_client(client_id)
        if client is None:
            return None, detect_provider(client_id, [], None)
        uris = [str(u) for u in (client.redirect_uris or [])]
        doc = getattr(client, "cimd_document", None)
        if doc is not None:
            uris += [str(u) for u in (getattr(doc, "redirect_uris", None) or [])]
        name = getattr(client, "client_name", None) or (getattr(doc, "client_name", None) if doc else None)
        return name, detect_provider(client_id, uris, name)

    async def put_managed_client(self, client_id: str, secret: str, redirect_uris: list[str], name: str) -> None:
        await self._client_store.put(
            key=client_id,
            value=ProxyDCRClient(
                client_id=client_id,
                client_secret=secret,
                client_secret_expires_at=None,
                redirect_uris=[AnyUrl(u) for u in redirect_uris],
                grant_types=["authorization_code", "refresh_token"],
                response_types=["code"],
                scope=SCOPE,
                token_endpoint_auth_method="client_secret_post",
                application_type="web",
                client_name=name,
                allowed_redirect_uri_patterns=self._allowed_client_redirect_uris,
            ),
        )

    async def update_managed_client(self, client_id: str, *, secret: str | None = None,
                                    redirect_uris: list[str] | None = None, name: str | None = None) -> None:
        client = await self._client_store.get(key=client_id)
        if client is None or not client.client_secret:
            raise ValueError("不是预创建的 OAuth 凭据")
        await self.put_managed_client(
            client_id,
            secret or client.client_secret,
            redirect_uris if redirect_uris is not None else [str(u) for u in client.redirect_uris or []],
            name or client.client_name or client_id,
        )

    async def delete_client(self, client_id: str) -> None:
        await self._client_store.delete(key=client_id)

    async def load_access_token(self, token: str) -> AccessToken | None:  # type: ignore[override]
        try:
            client_id = self.jwt_issuer.verify_token(token).get("client_id")
        except Exception:
            return None
        if not isinstance(client_id, str) or not client_id:
            return None
        if self._access_store is not None and self._access_store.oauth_revoked(client_id):
            return None
        validated = await super().load_access_token(token)
        if validated is None:
            return None
        # Re-check after awaiting upstream validation: revocation wins races.
        if self._access_store is not None and self._access_store.oauth_revoked(client_id):
            return None
        return validated.model_copy(update={"client_id": client_id})


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def generate_key() -> str:
    return "wpsk_" + secrets.token_urlsafe(32)


PASSWORD_FILE = "admin_password_hash"


def password_file(settings: Settings) -> Path:
    return settings.data_dir / PASSWORD_FILE


def _password_hash(settings: Settings) -> str | None:
    # A password changed in /admin is persisted here and wins over .env;
    # delete the file and restart to fall back to the .env password.
    try:
        stored = password_file(settings).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        stored = ""
    if stored:
        return stored
    if settings.admin_password_hash:
        return settings.admin_password_hash.get_secret_value()
    if settings.admin_password:
        if len(settings.admin_password.get_secret_value()) < 10:
            raise ValueError("WPS_MCP_ADMIN_PASSWORD must be at least 10 characters")
        return hash_password(settings.admin_password.get_secret_value())
    return None


def build_auth(
    settings: Settings, store: AccessStore | None = None
) -> tuple[AuthProvider, PasswordIdP | None, OAuthProxy | None]:
    """Returns (auth provider, password IdP used for OAuth login and /admin, OAuth proxy)."""
    signing = settings.jwt_signing_key.get_secret_value()
    verifiers: dict[str, TokenVerifier] = {}
    if settings.static_key_hashes:
        verifiers["static-keys"] = StaticKeyVerifier(settings.static_key_hashes, [SCOPE])
    if store is not None:
        verifiers["managed-keys"] = ManagedKeyVerifier(store, [SCOPE])

    password_hash = _password_hash(settings)
    idp = None
    if password_hash:
        idp = PasswordIdP(
            public_base_url=settings.public_base_url,
            signing_secret=signing,
            password_hash=password_hash,
            password_file=password_file(settings),
            max_failures=settings.login_max_failures,
            lockout_seconds=settings.login_lockout_seconds,
        )

    if not settings.enable_oauth:
        if not verifiers:
            raise ValueError("enable_oauth=false requires API keys (static or managed)")
        return MultiAuth(verifiers=verifiers, required_scopes=[SCOPE]), idp, None

    if idp is None:
        raise ValueError("OAuth requires WPS_MCP_ADMIN_PASSWORD or WPS_MCP_ADMIN_PASSWORD_HASH")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    proxy = GatewayOAuthProxy(
        access_store=store,
        upstream_authorization_endpoint=idp.authorization_endpoint,
        upstream_token_endpoint=settings.internal_url + "/idp/token",
        upstream_client_id=IDP_CLIENT_ID,
        upstream_client_secret=idp.client_secret,
        token_verifier=idp.verifier(),
        base_url=settings.public_base_url,
        redirect_path="/auth/callback",
        allowed_client_redirect_uris=settings.redirect_patterns,
        valid_scopes=[SCOPE],
        forward_pkce=True,
        forward_resource=False,
        token_endpoint_auth_method="client_secret_post",
        jwt_signing_key=hashlib.sha256(("proxy|" + signing).encode()).hexdigest()[:32].encode(),
        require_authorization_consent=True if settings.oauth_consent == "always" else "remember",
        enable_cimd=True,
    )
    if not verifiers:
        return proxy, idp, proxy
    return MultiAuth(server=proxy, verifiers=verifiers, server_source_id="oauth"), idp, proxy
