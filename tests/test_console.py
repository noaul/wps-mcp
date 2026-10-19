"""Admin console API + per-credential permission enforcement."""

import asyncio
import contextlib
import json
import re
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from wps_mcp.access import AccessError, AccessStore, normalize_access, tool_allowed
from wps_mcp.auth import detect_provider

from .conftest import PASSWORD
from .test_http import CLIENT_REDIRECT, _oauth_login, server  # noqa: F401  (fixture re-export)


# ------------------------------------------------------------------ unit
def test_normalize_access_rules():
    assert normalize_access({"mode": "full"})["capabilities"] == []
    with pytest.raises(AccessError):
        normalize_access({"mode": "capabilities", "capabilities": []})
    with pytest.raises(AccessError):
        normalize_access({"mode": "capabilities", "capabilities": ["files.delete_everything"]})
    with pytest.raises(AccessError):
        normalize_access({"mode": "full", "write_scope": "selected", "write_folders": []})
    a = normalize_access({"mode": "capabilities", "capabilities": ["files.read"], "write_scope": "selected",
                          "write_folders": ["ai"]})
    assert a["write_folders"] == [{"id": "ai", "name": ""}]
    assert tool_allowed(a, "read_document") and tool_allowed(a, "gateway_status")
    assert not tool_allowed(a, "create_document") and not tool_allowed(a, "kdocs_call")


def test_store_keys(tmp_path):
    store = AccessStore(tmp_path / "access.json")
    rec, token = store.create_key("LobeHub", {"mode": "full"})
    assert token.startswith("wpsk_") and "sha256" not in rec
    assert store.match_key(token)["id"] == rec["id"]
    assert store.match_key(token + "x") is None
    store.update_key(rec["id"], enabled=False)
    assert store.match_key(token) is None
    store.update_key(rec["id"], enabled=True)
    _, new_token = store.rotate_key(rec["id"])
    assert store.match_key(token) is None and store.match_key(new_token)
    # a second store instance sees the persisted file
    assert AccessStore(tmp_path / "access.json").match_key(new_token)
    assert oct((tmp_path / "access.json").stat().st_mode & 0o777) == "0o600"


# ------------------------------------------------------------------ console helpers
@contextlib.asynccontextmanager
async def console(base: str):
    async with httpx.AsyncClient(base_url=base, follow_redirects=False) as http:
        r = await http.post("/admin", data={"password": PASSWORD})
        assert r.status_code == 303
        csrf = (await http.get("/admin/api/session")).json()["csrf"]
        yield http, csrf


def _h(csrf, base):
    return {"x-csrf-token": csrf, "origin": base}


async def test_console_auth_and_csrf(server):
    base = server()
    async with httpx.AsyncClient(base_url=base) as anon:
        assert (await anon.get("/admin/api/credentials")).status_code == 401
        page = await anon.get("/admin")
        assert "网关密码" in page.text  # login form
    async with console(base) as (http, csrf):
        page = await http.get("/admin")
        assert "/admin/assets/app.js" in page.text
        assert "script-src 'self'" in page.headers["content-security-policy"]
        assert (await http.get("/admin/assets/app.js")).status_code == 200
        r = await http.post("/admin/api/keys", json={"name": "x", "access": {"mode": "full"}})
        assert r.status_code == 403  # no CSRF header
        r = await http.post("/admin/api/keys", json={"name": "x", "access": {"mode": "full"}},
                            headers={"x-csrf-token": csrf, "origin": "https://evil.example"})
        assert r.status_code == 403  # cross-origin
        r = await http.post("/admin/api/keys", json={"name": "", "access": {"mode": "full"}}, headers=_h(csrf, base))
        assert r.status_code == 400 and "名称" in r.json()["error"]
        ov = (await http.get("/admin/api/overview")).json()
        assert {c["id"] for c in ov["capabilities"]} >= {"files.read", "files.edit", "advanced.call"}


async def test_managed_key_permissions(server, fake_cli):
    fake_cli.seed({
        "ai": {"id": "ai", "name": "AI", "parent_id": "0"},
        "in": {"id": "in", "name": "in.docx", "parent_id": "ai", "paragraphs": ["a"]},
        "out": {"id": "out", "name": "out.docx", "parent_id": "0", "paragraphs": ["b"]},
    })
    base = server()
    async with console(base) as (http, csrf):
        r = await http.post("/admin/api/keys", headers=_h(csrf, base), json={
            "name": "只读", "access": {"mode": "capabilities", "capabilities": ["files.read"]}})
        assert r.status_code == 200, r.text
        ro_id, ro_token = r.json()["key"]["id"], r.json()["token"]
        r = await http.post("/admin/api/keys", headers=_h(csrf, base), json={
            "name": "编辑AI目录", "access": {"mode": "capabilities", "capabilities": ["files.read", "files.edit"],
                                         "write_scope": "selected", "write_folders": [{"id": "ai", "name": "AI"}]}})
        ed_token = r.json()["token"]

        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=ro_token)) as c:
            names = {t.name for t in await c.list_tools()}
            assert "read_document" in names and "gateway_status" in names
            assert "create_document" not in names and "kdocs_call" not in names
            with pytest.raises(ToolError, match="没有使用 create_document 的权限"):
                await c.call_tool("create_document", {"name": "x", "content": "y"})
            await c.call_tool("word_get_paragraphs", {"file": "out"})

        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=ed_token)) as c:
            await c.call_tool("word_replace_text", {"file": "in", "find_text": "a", "replace_text": "A"})
            with pytest.raises(ToolError, match="不在允许写入的目录内"):
                await c.call_tool("word_replace_text", {"file": "out", "find_text": "b", "replace_text": "B"})
        assert fake_cli.state()["files"]["in"]["paragraphs"] == ["A"]
        assert fake_cli.state()["files"]["out"]["paragraphs"] == ["b"]

        # upgrade the read-only key live; no reconnect of the policy needed
        r = await http.patch(f"/admin/api/keys/{ro_id}", headers=_h(csrf, base),
                             json={"access": {"mode": "capabilities", "capabilities": ["files.read", "files.create"]}})
        assert r.status_code == 200
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=ro_token)) as c:
            assert "create_document" in {t.name for t in await c.list_tools()}

        # disable -> no tools, calls refused
        await http.patch(f"/admin/api/keys/{ro_id}", headers=_h(csrf, base), json={"enabled": False})
        with pytest.raises(Exception):
            async with Client(StreamableHttpTransport(f"{base}/mcp", auth=ro_token)) as c:
                await c.list_tools()

        # rotate -> old token dead, new token works
        r = await http.post(f"/admin/api/keys/{ro_id}/rotate", headers=_h(csrf, base))
        await http.patch(f"/admin/api/keys/{ro_id}", headers=_h(csrf, base), json={"enabled": True})
        new_token = r.json()["token"]
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=new_token)) as c:
            assert await c.list_tools()

        audit = (await http.get("/admin/api/audit")).json()["entries"]
        tools = [e["tool"] for e in audit]
        assert "admin.key.create" in tools and "admin.key.rotate" in tools and "mcp.create_document" in tools
        creds = (await http.get("/admin/api/credentials")).json()
        assert all("sha256" not in k for k in creds["keys"])
        assert creds["keys"][0]["last_used_at"]


async def _oauth_token(base: str) -> str:
    r = await _oauth_login(base, PASSWORD)
    q = parse_qs(urlparse(r.headers["location"]).query)
    meta = r.extensions["oauth"]
    async with httpx.AsyncClient() as http:
        tok = await http.post(f"{base}/token", data={
            "grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": CLIENT_REDIRECT,
            "client_id": meta["client_id"], "code_verifier": meta["verifier"], "resource": f"{base}/mcp"})
    return tok.json()["access_token"]


async def test_oauth_client_registered_and_controlled(server):
    base = server()
    async with console(base) as (http, csrf):
        # new OAuth clients default to read-only
        r = await http.put("/admin/api/defaults", headers=_h(csrf, base), json={
            "oauth_access": {"mode": "capabilities", "capabilities": ["files.read"]}, "oauth_enabled": True})
        assert r.status_code == 200
        token = await _oauth_token(base)
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=token)) as c:
            names = {t.name for t in await c.list_tools()}
        assert "read_document" in names and "create_document" not in names

        creds = (await http.get("/admin/api/credentials")).json()
        assert len(creds["oauth"]) == 1
        client = creds["oauth"][0]
        assert client["name"] == "ChatGPT-like"  # taken from the DCR client_name

        await http.patch("/admin/api/oauth", headers=_h(csrf, base), json={"client_id": client["client_id"], "enabled": False})
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=token)) as c:
            assert await c.list_tools() == []
            with pytest.raises(ToolError, match="已被管理员禁用"):
                await c.call_tool("gateway_status", {})

        r = await http.request("DELETE", "/admin/api/oauth", headers=_h(csrf, base), json={"client_id": client["client_id"]})
        assert r.status_code == 200


async def test_console_wps_reauthorize(server, fake_cli, monkeypatch):
    monkeypatch.setenv("FAKE_LOGIN_DELAY", "0.5")
    base = server(kdocs_token=None)
    async with console(base) as (http, csrf):
        ov = (await http.get("/admin/api/overview")).json()
        assert ov["token_source"] == "cli-store" and ov["kdocs"]["ok"] is False
        r = await http.post("/admin/api/wps-login", headers=_h(csrf, base))
        assert "auth-guide?auth_code=FAKECODE" in r.json()["job"]["url"]
        for _ in range(40):
            job = (await http.get("/admin/api/wps-login")).json()["job"]
            if job["done"]:
                break
            await asyncio.sleep(0.1)
        assert job["ok"] is True
        ov = (await http.get("/admin/api/overview?check=1")).json()
        assert ov["kdocs"]["ok"] is True
    assert fake_cli.store.read_text() == "good-token"


@pytest.mark.parametrize("provider, callback, alternate_callback", [
    ("claude", "https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback"),
    # Synthetic callbacks: Gemini's actual callback must be supplied by the user.
    ("gemini", "https://gemini.google.com/test-callback", "https://gemini.google.com/test-callback-2"),
])
async def test_managed_oauth_credentials(server, provider, callback, alternate_callback):
    base = server()
    async with console(base) as (http, csrf):
        body = {"provider": provider, "name": f"工作 {provider}"}
        if provider == "gemini":
            missing = await http.post("/admin/api/oauth", headers=_h(csrf, base), json=body)
            assert missing.status_code == 400 and "回调 URL" in missing.json()["error"]
            body["redirect_uris"] = [callback]
        r = await http.post("/admin/api/oauth", headers=_h(csrf, base),
                            json=body)
        assert r.status_code == 200, r.text
        client_id, secret = r.json()["client"]["client_id"], r.json()["client_secret"]
        assert client_id.startswith(f"{provider}-wps-") and r.json()["client"]["redirect_uris"][0] == callback
        bad = await http.post("/admin/api/oauth", headers=_h(csrf, base),
                              json={"provider": provider, "name": "x", "redirect_uris": ["http://evil.example/cb"]})
        assert bad.status_code == 400

        async def exchange(secret_value, basic=False):
            r = await _oauth_login(base, PASSWORD, client_id=client_id, redirect=callback)
            q = parse_qs(urlparse(r.headers["location"]).query)
            data = {"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": callback,
                    "code_verifier": r.extensions["oauth"]["verifier"], "resource": f"{base}/mcp"}
            kwargs = {}
            if basic:
                kwargs["auth"] = (client_id, secret_value)
            else:
                data.update(client_id=client_id, client_secret=secret_value)
            async with httpx.AsyncClient() as h:
                return await h.post(f"{base}/token", data=data, **kwargs)

        tok = await exchange(secret)                      # client_secret_post
        assert tok.status_code == 200, tok.text
        assert (await exchange(secret, basic=True)).status_code == 200   # client_secret_basic
        assert (await exchange("wrong-secret")).status_code in (400, 401)

        # pre-created credentials default to read-only
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=tok.json()["access_token"])) as c:
            names = {t.name for t in await c.list_tools()}
        assert "read_document" in names and "create_document" not in names

        creds = (await http.get("/admin/api/credentials")).json()["oauth"]
        rec = next(c for c in creds if c["client_id"] == client_id)
        assert rec["provider"] == provider and rec["managed"] and rec["last_used_at"]

        # rotate -> old secret rejected, new accepted
        r = await http.post("/admin/api/oauth/rotate", headers=_h(csrf, base), json={"client_id": client_id})
        new_secret = r.json()["client_secret"]
        assert (await exchange(secret)).status_code in (400, 401)
        assert (await exchange(new_secret)).status_code == 200

        # callback URL change is enforced at /authorize
        r = await http.patch("/admin/api/oauth", headers=_h(csrf, base),
                             json={"client_id": client_id, "redirect_uris": [alternate_callback]})
        assert r.status_code == 200
        async with httpx.AsyncClient() as h:
            r = await h.get(f"{base}/authorize", params={"response_type": "code", "client_id": client_id,
                            "redirect_uri": callback, "code_challenge": "x" * 43, "code_challenge_method": "S256"})
        assert r.status_code == 400

        # delete removes the client from the OAuth server too
        r = await http.request("DELETE", "/admin/api/oauth", headers=_h(csrf, base), json={"client_id": client_id})
        assert r.status_code == 200
        async with httpx.AsyncClient() as h:
            r = await h.get(f"{base}/authorize", params={"response_type": "code", "client_id": client_id,
                            "redirect_uri": alternate_callback})
        assert r.status_code == 400


@pytest.mark.parametrize("client_id, redirects, name, expected", [
    ("registered-client", ["https://gemini.google.com/test-callback"], None, "gemini"),
    ("https://gemini.google.com/client-metadata.json", [], None, "gemini"),
    ("registered-client", [], "Gemini", "gemini"),
    ("registered-client", ["https://gemini.google.com.evil.example/callback"], None, "other"),
    ("registered-client", ["https://drive.google.com/callback"], None, "other"),
])
def test_gemini_provider_detection(client_id, redirects, name, expected):
    assert detect_provider(client_id, redirects, name) == expected


def test_existing_gemini_client_reclassified_without_changing_policy(tmp_path):
    store = AccessStore(tmp_path / "access.json")
    store.oauth_client("existing-client", "My Gemini", "other")
    store.update_oauth("existing-client", name="Custom name", enabled=False,
                       access={"mode": "capabilities", "capabilities": ["files.read"]})
    previous = store.oauth_client("existing-client")

    updated = store.oauth_client("existing-client", "Gemini", "gemini")
    assert updated == dict(previous, provider="gemini")
    assert AccessStore(tmp_path / "access.json").oauth_record("existing-client") == dict(updated, client_id="existing-client")
    assert store.oauth_client("existing-client", provider="other") == updated


async def test_dcr_client_provider_detection(server):
    base = server()
    token = await _oauth_token(base)  # registers with a chatgpt.com redirect
    async with Client(StreamableHttpTransport(f"{base}/mcp", auth=token)) as c:
        await c.list_tools()
    async with console(base) as (http, csrf):
        creds = (await http.get("/admin/api/credentials")).json()["oauth"]
    assert creds[0]["provider"] == "chatgpt" and creds[0]["managed"] is False


async def test_console_change_password(server, tmp_path):
    base = server()
    new_password = "brand-new-password-42"
    async with console(base) as (http, csrf), console(base) as (other, _):
        ov = (await http.get("/admin/api/overview")).json()
        assert ov["password"]["source"] == "env"
        url = "/admin/api/password"
        r = await http.post(url, json={"current": "wrong", "new": new_password}, headers=_h(csrf, base))
        assert r.status_code == 400 and "当前密码" in r.json()["error"]
        r = await http.post(url, json={"current": PASSWORD, "new": "short"}, headers=_h(csrf, base))
        assert r.status_code == 400 and "长度" in r.json()["error"]
        r = await http.post(url, json={"current": PASSWORD, "new": PASSWORD}, headers=_h(csrf, base))
        assert r.status_code == 400
        r = await http.post(url, json={"current": PASSWORD, "new": new_password}, headers=_h(csrf, base))
        assert r.status_code == 200, r.text
        new_csrf = r.json()["csrf"]
        assert new_csrf != csrf and r.json()["password"]["source"] == "console"
        # This browser got a fresh session; every other admin session is signed out.
        assert (await http.get("/admin/api/session")).json()["csrf"] == new_csrf
        assert (await other.get("/admin/api/session")).status_code == 401
        audit = (await http.get("/admin/api/audit")).json()["entries"]
        assert any(e["tool"] == "admin.password.change" and e["ok"] for e in audit)

    stored = tmp_path / "data" / "admin_password_hash"
    assert stored.read_text().startswith("$argon2") and oct(stored.stat().st_mode & 0o777) == "0o600"
    async with httpx.AsyncClient(base_url=base) as anon:
        assert (await anon.post("/admin", data={"password": PASSWORD})).status_code == 401
        assert (await anon.post("/admin", data={"password": new_password})).status_code == 303
    # OAuth login uses the new password too, and it survives a restart (file wins over .env).
    assert (await _oauth_login(server(), new_password)).status_code in (302, 303)
