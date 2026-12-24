"""ASGI application: Streamable HTTP (/mcp) + legacy SSE (/sse) on one origin."""

from __future__ import annotations

import asyncio
import logging
import time
from urllib.parse import urlparse

import fastmcp
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import BaseRoute, Mount, Route

from . import __version__
from .auth import TokenAuthSniffer, build_auth
from .config import Settings
from .kdocs import KdocsClient, KdocsError
from .access import AccessStore
from .tools import AccessMiddleware, Gateway, register_tools
from .webadmin import AdminPortal

logger = logging.getLogger(__name__)

TOKEN_FILE = "kdocs_token"
_DEEP_CACHE_SECONDS = 60

INSTRUCTIONS = """\
本服务连接用户的个人 WPS 云盘（金山文档）。
- 先用 search_files / list_folder / list_recent 找到文件，拿到 file_id；用户给出 kdocs.cn 链接时可直接传链接。
- 读取正文用 read_document（长文档按 page.next_offset 分页）。
- 新建用 create_document（智能文档 otl 排版最好；Word 用 docx；表格用 xlsx）。
- 修改：智能文档用 smart_doc_insert；Word 用 word_get_paragraphs → word_set_paragraph / word_replace_text / word_insert_text；
  表格用 sheet_info → sheet_read_range → sheet_write_range / sheet_append_rows；演示文稿用 slides_list → slide_replace_text。
- 其他能力（格式、批注、图表、多维表、导出等）：先 kdocs_reference 查官方文档，再用 kdocs_call 调用。
- 删除、覆盖、公开分享默认被网关禁止；创建或修改完成后把文档链接告诉用户。
"""


class URLKeyMiddleware:
    """Rewrite /k/<api-key>/<rest> to /<rest> with an Authorization header,
    for MCP clients that cannot configure custom headers."""

    def __init__(self, app, enabled: bool):
        self.app = app
        self.enabled = enabled

    async def __call__(self, scope, receive, send):
        if self.enabled and scope["type"] == "http" and scope["path"].startswith("/k/"):
            _, _, rest = scope["path"].partition("/k/")
            key, sep, tail = rest.partition("/")
            if key and sep:
                headers = [(k, v) for k, v in scope["headers"] if k != b"authorization"]
                headers.append((b"authorization", f"Bearer {key}".encode()))
                scope = dict(scope, headers=headers, path="/" + tail, raw_path=("/" + tail).encode(),
                             root_path=scope.get("root_path", "") + f"/k/{key}")
        await self.app(scope, receive, send)


def create_app(settings: Settings | None = None):
    settings = settings or Settings()  # type: ignore[call-arg]
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    fastmcp.settings.home = settings.data_dir / "fastmcp"

    client = KdocsClient(
        settings.kdocs_token.get_secret_value() if settings.kdocs_token else None,
        cli=settings.kdocs_cli,
        timeout_ms=settings.kdocs_timeout_ms,
        token_file=settings.data_dir / TOKEN_FILE,
    )
    store = AccessStore(settings.data_dir / "access.json")
    auth, idp, proxy = build_auth(settings, store)
    mcp = FastMCP(name="WPS 云文档", instructions=INSTRUCTIONS, version=__version__, auth=auth)
    gateway = Gateway(settings, client, store)
    register_tools(mcp, gateway)
    mcp.add_middleware(AccessMiddleware(gateway))

    if proxy is not None:
        names: dict[str, tuple[str | None, str]] = {}

        async def oauth_name(client_id: str) -> tuple[str | None, str]:
            if client_id not in names:
                names[client_id] = await proxy.describe_client(client_id)
            return names[client_id]

        gateway.oauth_name_lookup = oauth_name

    deep_cache: dict[str, object] = {}
    deep_lock = asyncio.Lock()

    @mcp.custom_route("/healthz", methods=["GET"], include_in_schema=False)
    async def healthz(request: Request):
        """Shallow by default; ?deep=1 makes one real kdocs call (cached 60 s)
        so external monitors can detect an expired kdocs token."""
        body: dict[str, object] = {"ok": True, "version": __version__, "kdocs_configured": client.configured}
        if request.query_params.get("deep") not in ("1", "true"):
            return JSONResponse(body)
        async with deep_lock:
            if not deep_cache or time.monotonic() - float(deep_cache["at"]) > _DEEP_CACHE_SECONDS:
                try:
                    await client.call("drive.list_latest_items", {"page_size": 1}, timeout_ms=15_000)
                    deep_cache.update(kdocs_ok=True, error=None)
                except KdocsError as exc:
                    deep_cache.update(kdocs_ok=False, error=f"[{exc.code}] {exc.message}")
                deep_cache["at"] = time.monotonic()
        body.update(kdocs_ok=deep_cache["kdocs_ok"], ok=bool(deep_cache["kdocs_ok"]))
        if deep_cache.get("error"):
            body["kdocs_error"] = deep_cache["error"]
        return JSONResponse(body, status_code=200 if body["ok"] else 503)

    @mcp.custom_route("/", methods=["GET"], include_in_schema=False)
    async def index(request: Request):
        base = settings.public_base_url
        lines = [
            "WPS MCP gateway",
            f"Streamable HTTP: {base}{settings.mcp_path}",
        ]
        if settings.enable_sse:
            lines.append(f"SSE (legacy):    {base}{settings.sse_path}")
        if idp is not None:
            lines.append(f"Admin:           {base}/admin")
        return PlainTextResponse("\n".join(lines) + "\n")

    if idp is not None:
        admin = AdminPortal(
            idp=idp, client=client, store=store, audit=gateway.audit,
            public_base_url=settings.public_base_url,
            signing_secret=settings.jwt_signing_key.get_secret_value(),
            token_file=settings.data_dir / TOKEN_FILE, env_token_set=settings.kdocs_token is not None,
            env_key_names=sorted(set(settings.static_key_hashes.values())),
            global_policy={
                "read_root_folder_ids": settings.read_roots,
                "write_root_folder_ids": settings.write_roots,
                "allow_destructive": settings.allow_destructive,
                "allow_public_share": settings.allow_public_share,
                "generic_call": settings.enable_generic_call,
            },
            mcp_path=settings.mcp_path, sse_path=settings.sse_path if settings.enable_sse else None,
            oauth_enabled=proxy is not None, proxy=proxy,
        )
        for route in [*(idp.routes() if proxy is not None else []), *admin.routes()]:
            mcp.custom_route(route.path, methods=list(route.methods or []), include_in_schema=False)(route.endpoint)

    host = urlparse(settings.public_base_url).hostname or "localhost"
    http_kwargs = dict(allowed_hosts=[host, "127.0.0.1", "localhost"], allowed_origins=[settings.public_base_url])
    # Build the SSE app first: building an app re-targets the OAuth resource URL
    # (and token audience) to that app's path, and OAuth must stay bound to /mcp.
    # SSE is for legacy clients, which authenticate with API keys; tokens minted
    # for /mcp are accepted there too.
    sse_routes: list[BaseRoute] = []
    if settings.enable_sse:
        sse_app = mcp.http_app(path=settings.sse_path, transport="sse", **http_kwargs)
        sse_routes = [
            r for r in sse_app.router.routes
            if isinstance(r, (Route, Mount)) and not r.path.startswith("/.well-known/")
        ]

    # Stateless: every request carries its own credentials and nothing is kept
    # per session. Stateful sessions expire (idle timeout, restarts) and some
    # clients (LobeHub) keep sending the dead Mcp-Session-Id instead of
    # re-initializing, which surfaces as "Session not found".
    app = mcp.http_app(path=settings.mcp_path, transport="http", stateless_http=True, **http_kwargs)
    known = {getattr(r, "path", None) for r in app.router.routes}
    app.router.routes.extend(r for r in sse_routes if r.path not in known)

    # Some clients discover the protected resource from the origin first.
    root = "/.well-known/oauth-protected-resource"
    if proxy is not None and root not in known:
        resource = next((route for route in app.router.routes
                         if isinstance(route, Route) and route.path == root + settings.mcp_path), None)
        if resource is not None:
            app.router.routes.append(Route(root, resource.endpoint, methods=list(resource.methods or ["GET"])))

    app.state.gateway = gateway
    app.state.settings = settings
    wrapped = TokenAuthSniffer(app) if proxy is not None else app
    if settings.enable_url_key:
        return URLKeyMiddleware(wrapped, enabled=True)
    return wrapped
