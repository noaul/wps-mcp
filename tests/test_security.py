import asyncio
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from wps_mcp.server import create_app
from wps_mcp.access import AccessError, AccessStore
from wps_mcp.policy import Policy, PolicyError, is_destructive, is_public_share, is_read_only
from wps_mcp.kdocs import KdocsClient, build_command

from .test_console import _h, _oauth_token, console
from .conftest import PASSWORD
from .test_http import CLIENT_REDIRECT, _oauth_login, server
from .test_tools import build


async def test_generic_batch_move_checks_every_source(make_settings, fake_cli):
    fake_cli.seed({
        "allowed": {"id": "allowed", "name": "allowed", "parent_id": "0"},
        "outside": {"id": "outside", "name": "outside.docx", "parent_id": "0"},
    })
    async with Client(build(make_settings(write_root_folder_ids="allowed"))) as client:
        with pytest.raises(ToolError, match="安全策略"):
            await client.call_tool("kdocs_call", {
                "tool": "drive.move_file",
                "params": {"file_ids": ["outside"], "dst_parent_id": "allowed"},
            })
    assert not any(call["tool"] == "drive.move_file" for call in fake_cli.state()["calls"])


async def test_query_flag_cannot_bypass_write_scope(make_settings, fake_cli):
    fake_cli.seed({"outside": {"id": "outside", "name": "outside.xlsx", "parent_id": "0"}})
    async with Client(build(make_settings(write_root_folder_ids="allowed"))) as client:
        with pytest.raises(ToolError, match="安全策略"):
            await client.call_tool("kdocs_call", {
                "tool": "sheet.update_range_data",
                "params": {"file_id": "outside", "verb": "query", "rangeData": []},
            })


async def test_nested_delete_is_destructive(make_settings, fake_cli):
    async with Client(build(make_settings())) as client:
        with pytest.raises(ToolError, match="不可逆"):
            await client.call_tool("kdocs_call", {
                "tool": "otl.block_update",
                "params": {"file_id": "doc", "params": [
                    {"operation": "delete_table_rows", "blockId": "table", "count": 1},
                ]},
            })
    assert not any(call["tool"] == "otl.block_update" for call in fake_cli.state().get("calls", []))


async def test_dbsheet_public_share_is_blocked(make_settings, fake_cli):
    async with Client(build(make_settings(allow_public_share=False))) as client:
        with pytest.raises(ToolError, match="公开分享"):
            await client.call_tool("kdocs_call", {
                "tool": "dbsheet.share_open_view",
                "params": {"file_id": "db", "sheet_id": 1, "view_id": "B",
                           "body": {"permission": "read", "share_to": "anyone", "view_type": "G0"}},
            })
    assert not any(call["tool"] == "dbsheet.share_open_view" for call in fake_cli.state().get("calls", []))


async def test_replace_file_content_honors_destructive_switch(make_settings, fake_cli):
    fake_cli.seed({"doc": {"id": "doc", "name": "doc.md", "parent_id": "0"}})
    async with Client(build(make_settings(allow_destructive=False))) as client:
        with pytest.raises(ToolError, match="不可逆"):
            await client.call_tool("replace_file_content", {
                "file_id": "doc", "content_markdown": "replacement", "backup": False,
            })
    assert not any(call["tool"] == "drive.upload_replace_file" for call in fake_cli.state().get("calls", []))


async def test_deleted_oauth_client_cannot_reuse_old_token(server):
    base = server()
    token = await _oauth_token(base)
    async with Client(StreamableHttpTransport(f"{base}/mcp", auth=token)) as client:
        await client.list_tools()
    async with console(base) as (http, csrf):
        client_id = (await http.get("/admin/api/credentials")).json()["oauth"][0]["client_id"]
        response = await http.request("DELETE", "/admin/api/oauth", headers=_h(csrf, base),
                                      json={"client_id": client_id})
        assert response.status_code == 200
    async with httpx.AsyncClient() as http:
        response = await http.post(f"{base}/mcp", headers={"Authorization": f"Bearer {token}"},
                                   json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert response.status_code == 401


async def test_deep_health_checks_are_coalesced(make_settings, monkeypatch):
    app = create_app(make_settings(enable_oauth=False))
    calls = 0

    async def fake_call(*args, **kwargs):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.03)
        return SimpleNamespace(data={})

    monkeypatch.setattr(app.state.gateway.client, "call", fake_call)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://127.0.0.1:8787") as http:
        responses = await asyncio.gather(*(http.get("/healthz?deep=1") for _ in range(10)))
    assert all(response.status_code == 200 for response in responses)
    assert calls == 1


def test_oauth_revocation_survives_store_reload(tmp_path):
    path = tmp_path / "access.json"
    store = AccessStore(path)
    store.oauth_client("old-client")
    store.delete_oauth("old-client")
    reloaded = AccessStore(path)
    reloaded.set_defaults(oauth_enabled=True, oauth_access={"mode": "full"})
    assert reloaded.oauth_client("old-client")["enabled"] is False
    assert "old-client" not in reloaded.snapshot()["oauth_clients"]
    with pytest.raises(AccessError):
        reloaded.create_managed_oauth("old-client", provider="chatgpt", name="reused",
                                      redirect_uris=["https://chatgpt.com/cb"])


@pytest.mark.parametrize("tool,params", [
    ("sheet.update_range_data", {"verb": "query"}),
    ("drive.move_file", {"verb": "query"}),
    ("wps.texts.replace", {"verb": "query"}),
    ("wps.revisions.accept_by_author", {"verb": "query"}),
    ("wps.texts.style", {}),
    ("wps.unknown.get", {}),
])
def test_only_reviewed_query_tools_are_read_only(tool, params):
    assert is_read_only(tool, params) is False


@pytest.mark.parametrize("tool,params", [
    ("dbsheet.share_open_view", {"body": {"share_to": "anyone"}}),
    ("dbsheet.share_update_permission", {"body": {"share_to": "anyone"}}),
])
def test_nested_public_sharing_is_recognized(tool, params):
    assert is_public_share(tool, params) is True


@pytest.mark.parametrize("params", [
    {"params": [{"operation": "delete_table_columns", "count": 1}]},
    {"params": [{"operation": "update_content", "blockId": "doc", "content": []}]},
])
def test_nested_destructive_operations_are_recognized(params):
    assert is_destructive("otl.block_update", params) is True


@pytest.mark.parametrize("backup", [True, False])
async def test_explicitly_enabled_replace_still_works(make_settings, fake_cli, backup):
    fake_cli.seed({"doc": {"id": "doc", "name": "doc.md", "parent_id": "0"}})
    async with Client(build(make_settings(allow_destructive=True))) as client:
        await client.call_tool("replace_file_content", {
            "file_id": "doc", "content_markdown": "replacement", "backup": backup,
        })
    calls = [call["tool"] for call in fake_cli.state()["calls"]]
    assert "drive.upload_replace_file" in calls
    assert ("drive.save_as_file" in calls) is backup


@pytest.mark.parametrize("tool", ["auth.logout", "auth.login", "upgrade.force"])
def test_generic_tools_cannot_execute_cli_admin_commands(tool):
    with pytest.raises(ValueError):
        build_command(tool)


async def test_generic_move_rejects_mixed_source_batch(fake_cli):
    fake_cli.seed({
        "allowed": {"id": "allowed", "name": "allowed", "parent_id": "0"},
        "inside": {"id": "inside", "name": "a.docx", "parent_id": "allowed"},
        "outside": {"id": "outside", "name": "b.docx", "parent_id": "0"},
    })
    policy = Policy(KdocsClient("good-token", cli=fake_cli.path), ["allowed"], False, False)
    with pytest.raises(PolicyError):
        await policy.check_generic("drive.move_file", {
            "file_ids": ["inside", "outside"], "dst_parent_id": "allowed",
        })
    assert await policy.check_generic("drive.move_file", {
        "file_ids": ["inside"], "dst_parent_id": "allowed",
    }) is False


async def test_deep_health_failures_are_coalesced(make_settings, monkeypatch):
    from wps_mcp.kdocs import KdocsError

    app = create_app(make_settings(enable_oauth=False))
    calls = 0

    async def fake_call(*args, **kwargs):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.03)
        raise KdocsError("401", "token expired")

    monkeypatch.setattr(app.state.gateway.client, "call", fake_call)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://127.0.0.1:8787") as http:
        responses = await asyncio.gather(*(http.get("/healthz?deep=1") for _ in range(10)))
        assert (await http.get("/healthz")).status_code == 200
    assert all(response.status_code == 503 for response in responses)
    assert calls == 1


@pytest.mark.parametrize("tool,params", [
    ("drive.create_empty_file", {"file_id": "inside", "name": "escaped", "file_extension": "md"}),
    ("drive.create_empty_file", {"file_ids": ["inside"], "name": "escaped", "file_extension": "md"}),
    ("drive.create_folder", {"parent_id": "allowed", "parent_path": ["..", "outside"], "name": "escaped"}),
    ("form.lite.publish_draft", {"file_id": "inside", "form_id": "outside", "parent_id": "allowed"}),
])
async def test_decoy_target_cannot_authorize_unrelated_writes(make_settings, fake_cli, tool, params):
    fake_cli.seed({
        "allowed": {"id": "allowed", "name": "allowed", "parent_id": "0"},
        "inside": {"id": "inside", "name": "a.docx", "parent_id": "allowed"},
    })
    async with Client(build(make_settings(write_root_folder_ids="allowed"))) as client:
        with pytest.raises(ToolError, match="安全策略"):
            await client.call_tool("kdocs_call", {"tool": tool, "params": params})
    assert not any(call["tool"] == tool for call in fake_cli.state().get("calls", []))


@pytest.mark.parametrize("tool", [
    "otl.block_query", "drive.list_document_comments", "drive.get_file_inline_comments",
    "sheet.get_filters", "sheet.get_chart_information", "sheet.get_pivot_tables",
])
async def test_reviewed_reads_ignore_write_scope(fake_cli, tool):
    fake_cli.seed({"outside": {"id": "outside", "parent_id": "0"}})
    policy = Policy(KdocsClient("good-token", cli=fake_cli.path), ["allowed"], False, False)
    assert await policy.check_generic(tool, {"file_id": "outside"}) is True


def test_record_data_named_operation_is_not_a_command():
    assert not is_destructive("dbsheet.create_records", {
        "file_id": "db", "records": [{"fields": {"operation": "delete"}}],
    })


@pytest.mark.parametrize("tool,params", [
    ("drive.create_empty_file", {"parent_id": "allowed"}),
    ("create_empty_file", {"parent_id": "allowed"}),
    ("drive.create_folder", {"parent_id": "allowed"}),
    ("drive.move_file", {"file_ids": ["inside"], "dst_parent_id": "allowed"}),
    ("drive.copy_file", {"file_id": "inside", "dst_parent_id": "allowed"}),
    ("sheet.update_range_data", {"file_id": "inside"}),
])
async def test_reviewed_scoped_writes_still_work(fake_cli, tool, params):
    fake_cli.seed({
        "allowed": {"id": "allowed", "parent_id": "0"},
        "inside": {"id": "inside", "parent_id": "allowed"},
    })
    policy = Policy(KdocsClient("good-token", cli=fake_cli.path), ["allowed"], False, False)
    assert await policy.check_generic(tool, params) is False


@pytest.mark.parametrize("tool,params", [
    ("drive.create_empty_file", {"parent_id": "outside"}),
    ("drive.move_file", {"file_ids": ["inside"], "dst_parent_id": "outside"}),
    ("drive.copy_file", {"file_id": "inside", "dst_parent_id": "outside"}),
    ("drive.move_file", {"file_id": "inside", "parent_id": "allowed"}),
    ("sheet.unknown_mutation", {"file_id": "inside"}),
])
async def test_scoped_generic_requires_reviewed_actual_target(fake_cli, tool, params):
    fake_cli.seed({
        "allowed": {"id": "allowed", "parent_id": "0"},
        "inside": {"id": "inside", "parent_id": "allowed"},
        "outside": {"id": "outside", "parent_id": "0"},
    })
    policy = Policy(KdocsClient("good-token", cli=fake_cli.path), ["allowed"], False, False)
    with pytest.raises(PolicyError):
        await policy.check_generic(tool, params)


@pytest.mark.parametrize("managed", [False, True])
async def test_deleted_oauth_client_cannot_refresh(server, managed):
    base = server()
    async with console(base) as (http, csrf):
        cid, secret = None, None
        if managed:
            created = await http.post("/admin/api/oauth", headers=_h(csrf, base), json={
                "provider": "chatgpt", "name": "revocation test",
            })
            cid = created.json()["client"]["client_id"]
            secret = created.json()["client_secret"]
        login = await _oauth_login(base, PASSWORD, client_id=cid)
        meta = login.extensions["oauth"]
        cid = meta["client_id"]
        data = {"grant_type": "authorization_code", "client_id": cid,
                "code": parse_qs(urlparse(login.headers["location"]).query)["code"][0],
                "redirect_uri": CLIENT_REDIRECT, "code_verifier": meta["verifier"],
                "resource": f"{base}/mcp"}
        if secret:
            data["client_secret"] = secret
        tokens = await http.post("/token", data=data)
        assert tokens.status_code == 200, tokens.text
        async with Client(StreamableHttpTransport(f"{base}/mcp", auth=tokens.json()["access_token"])) as client:
            await client.list_tools()
        deleted = await http.request("DELETE", "/admin/api/oauth", headers=_h(csrf, base),
                                     json={"client_id": cid})
        assert deleted.status_code == 200
        refresh_data = {"grant_type": "refresh_token", "client_id": cid,
                        "refresh_token": tokens.json()["refresh_token"]}
        if secret:
            refresh_data["client_secret"] = secret
        refreshed = await http.post("/token", data=refresh_data)
        assert refreshed.status_code in (400, 401)
        assert (await http.get("/admin/api/credentials")).json()["oauth"] == []
