"""End-to-end HTTP tests against a real uvicorn server."""

import asyncio
import base64
import hashlib
import html
import re
import secrets
import socket
import threading
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import uvicorn
from fastmcp import Client
from fastmcp.client.transports import SSETransport, StreamableHttpTransport

from wps_mcp.server import create_app

from .conftest import API_KEY, PASSWORD

CLIENT_REDIRECT = "https://chatgpt.com/connector_platform_oauth_redirect"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(make_settings):
    started = []

    def start(**overrides):
        port = _free_port()
        base = f"http://127.0.0.1:{port}"
        settings = make_settings(public_base_url=base, port=port, **overrides)
        config = uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
        srv = uvicorn.Server(config)
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()
        for _ in range(100):
            if srv.started:
                break
            time.sleep(0.05)
        started.append((srv, thread))
        return base

    yield start
    for srv, thread in started:
        srv.should_exit = True
        thread.join(timeout=5)


async def test_unauthenticated_challenge(server):
    base = server()
    async with httpx.AsyncClient() as http:
        r = await http.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert r.status_code == 401
        assert "resource_metadata=" in r.headers["www-authenticate"]
        prm = (await http.get(f"{base}/.well-known/oauth-protected-resource/mcp")).json()
        assert prm["resource"] == f"{base}/mcp"
        assert prm["authorization_servers"]
        assert (await http.get(f"{base}/.well-known/oauth-protected-resource")).json() == prm
        meta = (await http.get(f"{base}/.well-known/oauth-authorization-server")).json()
        assert meta["registration_endpoint"].endswith("/register")
        assert "S256" in meta["code_challenge_methods_supported"]
        assert meta.get("client_id_metadata_document_supported") is True
        assert (await http.get(f"{base}/healthz")).json()["ok"] is True


@pytest.mark.parametrize("extra", [{}, {"token_endpoint_auth_method": "none"}])
async def test_public_registration(server, extra):
    base = server()
    async with httpx.AsyncClient() as http:
        response = await http.post(f"{base}/register", json={
            "redirect_uris": [CLIENT_REDIRECT], "client_name": "Browser", **extra,
        })
        assert response.status_code == 201
        client = response.json()
        assert client["client_id"] and client["token_endpoint_auth_method"] == "none"
        assert not client.get("client_secret")


async def test_static_key_streamable_and_sse(server):
    base = server()
    async with Client(StreamableHttpTransport(f"{base}/mcp", auth=API_KEY)) as c:
        names = {t.name for t in await c.list_tools()}
        assert "search_files" in names
    async with Client(SSETransport(f"{base}/sse", auth=API_KEY)) as c:
        assert "search_files" in {t.name for t in await c.list_tools()}
    with pytest.raises(Exception):
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth="wrong-key")) as c:
            await c.list_tools()


async def test_url_key(server):
    base = server(enable_url_key=True)
    async with Client(StreamableHttpTransport(f"{base}/k/{API_KEY}/mcp")) as c:
        assert "read_document" in {t.name for t in await c.list_tools()}
    async with Client(SSETransport(f"{base}/k/{API_KEY}/sse")) as c:
        assert "read_document" in {t.name for t in await c.list_tools()}


async def test_url_key_disabled_by_default(server):
    base = server()
    async with httpx.AsyncClient() as http:
        r = await http.post(f"{base}/k/{API_KEY}/mcp", json={})
        assert r.status_code == 404


def _form_fields(html: str) -> dict[str, str]:
    fields = {}
    for m in re.finditer(r"<input[^>]*>", html):
        tag = m.group(0)
        name = re.search(r"name=['\"]([^'\"]+)", tag)
        value = re.search(r"value=['\"]([^'\"]*)", tag)
        if name:
            fields[name.group(1)] = (value.group(1) if value else "").replace("&amp;", "&").replace("&#x27;", "'").replace("&quot;", '"')
    return fields


async def _oauth_login(base: str, password: str, client_id: str | None = None,
                       redirect: str = CLIENT_REDIRECT) -> httpx.Response:
    """Drive the browser part of the OAuth flow; returns the final redirect to the client.
    Without client_id the client registers dynamically (DCR) first."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    async with httpx.AsyncClient(follow_redirects=False) as http:
        if client_id is None:
            reg = (await http.post(f"{base}/register", json={
                "client_name": "ChatGPT-like", "redirect_uris": [redirect],
                "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            })).json()
            client_id = reg["client_id"]
        r = await http.get(f"{base}/authorize", params={
            "response_type": "code", "client_id": client_id, "redirect_uri": redirect,
            "code_challenge": challenge, "code_challenge_method": "S256", "state": "st-1",
            "scope": "wps", "resource": f"{base}/mcp",
        })
        # FastMCP consent screen
        if r.status_code == 302 and "/consent" in r.headers["location"]:
            r = await http.get(r.headers["location"] if r.headers["location"].startswith("http") else base + r.headers["location"])
        assert r.status_code == 200, (r.status_code, r.headers.get("location"), r.text[:500])
        fields = _form_fields(r.text)
        fields["action"] = "approve"
        r = await http.post(f"{base}/consent", data=fields, headers={"Sec-Fetch-Site": "same-origin", "Origin": base})
        assert r.status_code in (302, 303), r.text[:500]
        idp_url = r.headers["location"]
        assert "/idp/authorize" in idp_url
        login_page = await http.get(idp_url)
        assert "网关密码" in login_page.text
        form = _form_fields(login_page.text)
        form["password"] = password
        r = await http.post(f"{base}/idp/authorize", data=form)
        if r.status_code == 200:
            navigation = re.search(r"http-equiv='refresh' content='0;url=([^']+)'", r.text)
            assert navigation, "Successful login must navigate back to the OAuth proxy"
            callback = html.unescape(navigation.group(1))
        elif r.status_code == 302:
            callback = r.headers["location"]
        else:
            return r
        r = await http.get(callback)
        assert r.status_code in (302, 303), r.text[:500]
        r.extensions["oauth"] = {"client_id": client_id, "verifier": verifier}
        return r


async def test_full_oauth_flow(server):
    base = server()
    r = await _oauth_login(base, PASSWORD)
    final = urlparse(r.headers["location"])
    assert f"{final.scheme}://{final.netloc}{final.path}" == CLIENT_REDIRECT
    q = parse_qs(final.query)
    assert q["state"] == ["st-1"]
    meta = r.extensions["oauth"]
    async with httpx.AsyncClient() as http:
        tok = await http.post(f"{base}/token", data={
            "grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": CLIENT_REDIRECT,
            "client_id": meta["client_id"], "code_verifier": meta["verifier"], "resource": f"{base}/mcp",
        })
        assert tok.status_code == 200, tok.text
        tokens = tok.json()
        assert tokens["access_token"] and tokens["refresh_token"]

    async with Client(StreamableHttpTransport(f"{base}/mcp", auth=tokens["access_token"])) as c:
        status = await c.call_tool("gateway_status", {})
        assert status.structured_content["caller"]
    async with Client(SSETransport(f"{base}/sse", auth=tokens["access_token"])) as c:
        assert "search_files" in {t.name for t in await c.list_tools()}

    async with httpx.AsyncClient() as http:
        ref = await http.post(f"{base}/token", data={
            "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": meta["client_id"],
        })
        assert ref.status_code == 200, ref.text
        assert ref.json()["access_token"] != tokens["access_token"]


async def test_wrong_password_rejected(server):
    base = server()
    r = await _oauth_login(base, "not the password")
    assert r.status_code == 401
    assert "密码错误" in r.text


async def test_idp_rejects_foreign_client(server):
    base = server()
    async with httpx.AsyncClient() as http:
        r = await http.get(f"{base}/idp/authorize", params={
            "client_id": "evil", "redirect_uri": "https://evil.example/cb", "response_type": "code",
        })
        assert r.status_code == 400
        r = await http.post(f"{base}/idp/token", data={"grant_type": "authorization_code", "code": "x",
                                                       "client_id": "wps-mcp-gateway", "client_secret": "nope"})
        assert r.status_code == 401


async def test_deep_healthz(server, fake_cli):
    base = server(kdocs_token="stale")
    async with httpx.AsyncClient() as http:
        r = await http.get(f"{base}/healthz", params={"deep": "1"})
        assert r.status_code == 503 and r.json()["kdocs_ok"] is False
    base = server()
    async with httpx.AsyncClient() as http:
        r = await http.get(f"{base}/healthz", params={"deep": "1"})
        assert r.status_code == 200 and r.json()["kdocs_ok"] is True


async def test_stale_session_id_is_not_rejected(server):
    """Clients such as LobeHub keep a cached Mcp-Session-Id across gateway
    restarts and idle periods and do not re-initialize on 404. The gateway is
    stateless, so a stale id must not produce "Session not found"."""
    base = server()
    headers = {"authorization": f"Bearer {API_KEY}", "accept": "application/json, text/event-stream",
               "content-type": "application/json", "mcp-protocol-version": "2025-06-18",
               "mcp-session-id": "stale-session-from-before-a-restart"}
    async with httpx.AsyncClient() as http:
        r = await http.post(f"{base}/mcp", headers=headers,
                            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert r.status_code == 200, r.text
    assert "Session not found" not in r.text and "read_document" in r.text
