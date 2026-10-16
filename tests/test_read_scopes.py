"""Read boundaries must apply to every entry point, independently of writes."""
import json
from types import SimpleNamespace

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from fastmcp.client.transports import StreamableHttpTransport

from wps_mcp.access import AccessError, AccessStore, normalize_access
from wps_mcp.kdocs import KdocsClient, KdocsError
from wps_mcp.tools import Gateway
from wps_mcp.policy import Policy, PolicyError
from wps_mcp.readscope import ScopedReads
from .test_tools import build, payload, seeded
from .test_console import console, _h, _oauth_token
from .test_http import server


def test_read_scope_validation_and_legacy_defaults(tmp_path):
    assert normalize_access({"mode": "full"})["read_scope"] == "all"
    for fields in ({"read_scope": "invalid"}, {"read_scope": "selected"},
                   {"read_scope": "selected", "read_folders": ["0"]},
                   {"read_scope": "selected", "read_folders": [42]}):
        with pytest.raises(AccessError):
            normalize_access({"mode": "full", **fields})
    normalized = normalize_access({"mode": "full", "read_scope": "selected", "read_folders": ["ai"],
                                   "write_scope": "selected", "write_folders": ["other"]})
    assert normalized["read_folders"] == [{"id": "ai", "name": ""}]
    assert normalized["write_folders"] == [{"id": "other", "name": ""}]
    path = tmp_path / "access.json"
    path.write_text(json.dumps({"keys": [{"id": "old", "access": {"mode": "full"}}],
                                "oauth_clients": {"old": {"access": {"mode": "full"}}}}))
    snapshot = AccessStore(path).snapshot()
    assert snapshot["keys"][0]["access"]["read_scope"] == "all"
    assert snapshot["oauth_clients"]["old"]["access"]["read_scope"] == "all"


@pytest.mark.parametrize("tool,args", [
    ("get_file_info", {}), ("read_document", {}), ("word_get_paragraphs", {}),
    ("sheet_info", {}), ("sheet_read_range", {"range": "A1:B2"}),
    ("slides_list", {}), ("get_file_link", {}), ("get_download_link", {}),
])
async def test_direct_reads_deny_outside_scope(make_settings, seeded, tool, args):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        with pytest.raises(ToolError, match="允许读取"):
            await client.call_tool(tool, {"file": "secret", **args})
        assert payload(await client.call_tool("get_file_info", {"file": "doc"}))["id"] == "doc"


@pytest.mark.parametrize("tool,args", [("search_files", {"keyword": ""}), ("list_recent", {})])
async def test_discovery_filters_unreadable_files(make_settings, seeded, tool, args):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        result = payload(await client.call_tool(tool, args))
        assert {item.get("id", item.get("file", {}).get("id")) for item in result["items"]} == {"ai", "doc", "xls", "otl"}
        assert "私密" not in json.dumps(result, ensure_ascii=False)


async def test_nested_read_root_can_be_browsed_from_root(make_settings, seeded):
    seeded.seed({"nested": {"id": "nested", "name": "Nested", "parent_id": "ai", "type": "folder"}})
    async with Client(build(make_settings(read_root_folder_ids="nested"))) as client:
        result = payload(await client.call_tool("list_folder", {}))
        assert [item["id"] for item in result["items"]] == ["nested"]
        with pytest.raises(ToolError, match="允许读取"):
            await client.call_tool("list_folder", {"folder_id": "ai"})


@pytest.mark.parametrize("tool,params", [
    ("drive.read_file", {"file_id": "secret"}),
    ("wps.texts.content", {"file_id": "secret", "scope": "paragraphs", "verb": "query"}),
    ("drive.list_labels", {"file_id": "doc"}),
    ("drive.search_high_value_documents", {"file_id": "doc", "query": "秘密"}),
    ("drive.unknown_reader", {"file_id": "doc"}),
    ("drive.read_file", {"file_id": "doc", "task_id": "stolen-task"}),
    ("drive.get_file_info", {"file_id": "doc", "url": "https://www.kdocs.cn/l/secret"}),
    ("drive.get_file_info", {"file_id": "doc", "with_drive": True}),
])
async def test_generic_cannot_bypass_read_scope(make_settings, seeded, tool, params):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        with pytest.raises(ToolError, match="安全策略"):
            await client.call_tool("kdocs_call", {"tool": tool, "params": params})


async def test_copy_checks_source_but_write_scope_is_independent(make_settings, seeded):
    async with Client(build(make_settings(read_root_folder_ids="ai", write_root_folder_ids="secret"))) as client:
        await client.call_tool("create_document", {"name": "Blind create", "content": "new"})
        # Source is readable, destination is writable: neither must satisfy both.
        await client.call_tool("copy_file", {"file": "doc", "dst_folder_id": "secret"})
        await client.call_tool("word_replace_text", {"file": "secret", "find_text": "x", "replace_text": "y"})
        with pytest.raises(ToolError, match="允许读取"):
            await client.call_tool("copy_file", {"file": "secret", "dst_folder_id": "secret"})
    assert seeded.state()["files"]["secret"]["paragraphs"] == ["y"]


async def test_readback_does_not_fail_after_blind_write(make_settings, seeded):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        out = payload(await client.call_tool("word_set_paragraph", {"file": "secret", "paragraph_index": 1, "text": "new"}))
        assert out["ok"] and "readback" not in out
        with pytest.raises(ToolError, match="允许读取"):
            await client.call_tool("sheet_append_rows", {"file": "secret", "rows": [["new"]]})
    assert seeded.state()["files"]["secret"]["paragraphs"] == ["new"]
    assert not any(c["tool"] == "wps.texts.content" and c["params"].get("verb") == "query" for c in seeded.state()["calls"])


async def test_blind_write_response_never_returns_old_contents(make_settings, seeded, monkeypatch):
    settings = make_settings(read_root_folder_ids="ai")
    gw = Gateway(settings, KdocsClient('good-token', cli=settings.kdocs_cli))
    original = gw.client.call

    async def upstream(tool, params, **kwargs):
        if tool == 'wps.texts.replace':
            return SimpleNamespace(data={'original_content': 'private text', 'name': 'private name'})
        return await original(tool, params, **kwargs)

    monkeypatch.setattr(gw.client, 'call', upstream)
    assert await gw.call('wps.texts.replace', {'file_id': 'secret', 'find_text': 'x', 'replace_text': 'y'}) == {'ok': True}


async def test_blind_write_errors_cannot_disclose_contents(make_settings, seeded, monkeypatch):
    settings = make_settings(read_root_folder_ids="ai")
    gw = Gateway(settings, KdocsClient('good-token', cli=settings.kdocs_cli))
    original = gw.client.call

    async def upstream(tool, params, **kwargs):
        if tool == 'wps.texts.replace':
            raise KdocsError('400', 'private text in upstream error')
        return await original(tool, params, **kwargs)

    monkeypatch.setattr(gw.client, 'call', upstream)
    with pytest.raises(ToolError) as caught:
        await gw.call('wps.texts.replace', {'file_id': 'secret', 'find_text': 'x', 'replace_text': 'y'})
    assert 'private text' not in str(caught.value)


async def test_share_requires_read_before_changing_permissions(make_settings, seeded):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        with pytest.raises(ToolError, match="允许读取"):
            await client.call_tool('share_file', {'file': 'secret'})
    assert not any(c['tool'] == 'drive.share_file' for c in seeded.state()['calls'])


async def test_move_cannot_import_unreadable_file_into_readable_folder(make_settings, seeded):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        with pytest.raises(ToolError, match="允许读取"):
            await client.call_tool('move_files', {'file_ids': ['secret'], 'dst_folder_id': 'ai'})
    assert not any(c['tool'] == 'drive.move_file' for c in seeded.state()['calls'])


async def test_discovery_envelopes_and_continuations_are_private(make_settings, seeded):
    settings = make_settings()
    policy = Policy(KdocsClient('good-token', cli=settings.kdocs_cli), [], False, False,
                    read_constraints=[{'ai'}])
    reads = ScopedReads()
    calls = []

    async def upstream(tool, params):
        calls.append(params)
        return {'items': [
            {'file': {'id': 'doc', 'name': 'weekly'}, 'file_src': {'path': 'secret ancestor'}, 'highlights': {'text': ['weekly']}},
            {'file': {'id': 'secret', 'name': 'private'}, 'highlights': {'text': ['secret body']}},
        ], 'total': 1000, 'next_page_token': 'private-upstream-token', 'other': 'secret'}

    result = await reads.call(policy, 'key:A', 'drive.search_files', {'keyword': 'weekly'}, upstream)
    assert result['items'] == [{'file': {'id': 'doc', 'name': 'weekly'}, 'highlights': {'text': ['weekly']}}]
    assert 'total' not in result and 'other' not in result
    token = result['next_page_token']
    assert token != 'private-upstream-token'
    await reads.call(policy, 'key:A', 'drive.search_files', {'keyword': 'weekly', 'page_token': token}, upstream)
    assert calls[-1]['page_token'] == 'private-upstream-token'
    for caller, query in [('key:B', 'weekly'), ('key:A', 'other')]:
        with pytest.raises(PolicyError):
            await reads.call(policy, caller, 'drive.search_files', {'keyword': query, 'page_token': token}, upstream)
    # A cached ancestry must not keep access after a folder moves out of scope.
    seeded.seed({'sub': {'id': 'sub', 'name': 'sub', 'parent_id': 'ai'},
                 'nested': {'id': 'nested', 'name': 'nested', 'parent_id': 'sub'}})
    await policy.check_read_target({'file_id': 'nested'})
    seeded.seed({'sub': {'id': 'sub', 'name': 'sub', 'parent_id': '0'}})
    with pytest.raises(PolicyError, match='允许读取'):
        await policy.check_read_target({'file_id': 'nested'})


async def test_async_tasks_and_target_aliases_are_bound(make_settings, seeded):
    settings = make_settings()
    policy = Policy(KdocsClient('good-token', cli=settings.kdocs_cli), [], False, False,
                    read_constraints=[{'ai'}])
    reads = ScopedReads()

    async def upstream(tool, params):
        if params.get('task_id'):
            assert params['task_id'] == 'server-task'
            return {'status': 'done', 'content': 'safe'}
        return {'status': 'pending', 'task_id': 'server-task'}

    pending = await reads.call(policy, 'A', 'drive.read_file', {'file_id': 'doc'}, upstream)
    assert pending['task_id'] != 'server-task'
    done = await reads.call(policy, 'A', 'drive.read_file', {'file_id': 'doc', 'task_id': pending['task_id']}, upstream)
    assert done['content'] == 'safe'
    for caller, target in [('B', 'doc'), ('A', 'otl')]:
        with pytest.raises(PolicyError):
            await reads.call(policy, caller, 'drive.read_file', {'file_id': target, 'task_id': pending['task_id']}, upstream)


async def test_read_links_resolve_to_real_file(make_settings, seeded):
    async with Client(build(make_settings(read_root_folder_ids="ai"))) as client:
        result = payload(await client.call_tool('get_file_info', {'file': 'https://www.kdocs.cn/l/doc'}))
        assert result['id'] == 'doc'
        with pytest.raises(ToolError, match='允许读取'):
            await client.call_tool('get_file_info', {'file': 'https://www.kdocs.cn/l/secret'})
        await client.call_tool('kdocs_call', {'tool': 'drive.get_file_info', 'params': {'link_id': 'doc'}})


async def test_targeted_read_pagination_stays_usable(make_settings, seeded):
    settings = make_settings()
    policy = Policy(KdocsClient('good-token', cli=settings.kdocs_cli), [], False, False, read_constraints=[{'ai'}])
    reads = ScopedReads()

    async def upstream(tool, params):
        if params.get('page_token'):
            assert params['page_token'] == 'versions-page-2'
            return {'items': [{'version': 1}]}
        return {'items': [{'version': 2}], 'next_page_token': 'versions-page-2'}

    result = await reads.call(policy, 'A', 'drive.list_file_versions', {'file_id': 'doc'}, upstream)
    assert result['next_page_token'] != 'versions-page-2'
    result = await reads.call(policy, 'A', 'drive.list_file_versions', {'file_id': 'doc', 'page_token': result['next_page_token']}, upstream)
    assert result['items'] == [{'version': 1}]


async def test_dbsheet_offsets_are_opaque_and_bound_to_table(make_settings, seeded):
    settings = make_settings()
    policy = Policy(KdocsClient('good-token', cli=settings.kdocs_cli), [], False, False, read_constraints=[{'ai'}])
    reads = ScopedReads()

    async def upstream(tool, params):
        if params.get('offset'):
            assert params['offset'] == 'upstream-record-offset'
            return {'detail': {'records': [{'id': 'row2'}], 'offset': ''}}
        return {'detail': {'records': [{'id': 'row1'}], 'offset': 'upstream-record-offset'}}

    result = await reads.call(policy, 'A', 'dbsheet.list_records', {'file_id': 'doc', 'sheet_id': 1, 'offset': ''}, upstream)
    offset = result['detail']['offset']
    assert offset != 'upstream-record-offset'
    result = await reads.call(policy, 'A', 'dbsheet.list_records', {'file_id': 'doc', 'sheet_id': 1, 'offset': offset}, upstream)
    assert result['detail']['records'] == [{'id': 'row2'}]
    for caller, table in [('B', 1), ('A', 2)]:
        with pytest.raises(PolicyError):
            await reads.call(policy, caller, 'dbsheet.list_records', {'file_id': 'doc', 'sheet_id': table, 'offset': offset}, upstream)


async def test_real_cli_nested_envelopes_preserve_read_boundaries(make_settings, seeded, monkeypatch):
    monkeypatch.setenv('FAKE_KDOCS_NESTED', '1')
    async with Client(build(make_settings(read_root_folder_ids='ai'))) as client:
        result = payload(await client.call_tool('get_file_info', {'file': 'doc'}))
        assert result['id'] == 'doc'
        with pytest.raises(ToolError, match='允许读取'):
            await client.call_tool('get_file_info', {'file': 'secret'})
        for name, args in [('search_files', {'keyword': ''}), ('list_recent', {}), ('list_folder', {'folder_id': 'ai'})]:
            result = payload(await client.call_tool(name, args))
            assert 'doc' in {item['id'] for item in result['items']}
            assert 'secret' not in {item['id'] for item in result['items']}
        result = payload(await client.call_tool('read_document', {'file': 'otl'}))
        assert result['content'] == '# 笔记\n'


def test_nested_upstream_error_is_not_success():
    client = KdocsClient('good-token')
    response = b'{"code":0,"data":{"code":403,"msg":"denied","data":null}}'
    with pytest.raises(KdocsError, match='403'):
        client._parse('drive.get_file_info', 0, response, b'')


@pytest.mark.parametrize("kind", ["key", "oauth"])
async def test_live_credentials_enforce_independent_scopes(server, fake_cli, kind):
    fake_cli.seed({"ai": {"id": "ai", "name": "AI", "parent_id": "0"},
                   "doc": {"id": "doc", "name": "doc", "parent_id": "ai"},
                   "secret": {"id": "secret", "name": "secret", "parent_id": "0"}})
    base = server(read_root_folder_ids="ai")
    async with console(base) as (http, csrf):
        if kind == "key":
            response = await http.post("/admin/api/keys", headers=_h(csrf, base), json={"name": "Read scopes", "access": {"mode": "full"}})
            token, ident = response.json()["token"], response.json()["key"]["id"]
        else:
            token = await _oauth_token(base)
        async with Client(StreamableHttpTransport(base + "/mcp", auth=token)) as client:
            await client.call_tool("get_file_info", {"file": "doc"})
            if kind == "oauth":
                ident = (await http.get("/admin/api/credentials")).json()["oauth"][0]["client_id"]
            with pytest.raises(ToolError, match="允许读取"):
                await client.call_tool("get_file_info", {"file": "secret"})
            access = {"mode": "full", "read_scope": "selected", "read_folders": ["secret"],
                      "write_scope": "selected", "write_folders": ["ai"]}
            if kind == "key":
                response = await http.patch(f"/admin/api/keys/{ident}", headers=_h(csrf, base), json={"access": access})
            else:
                response = await http.patch("/admin/api/oauth", headers=_h(csrf, base), json={"client_id": ident, "access": access})
            assert response.status_code == 200, response.text
            # Global and credential read roots intersect, even on an existing connection.
            for fid in ("doc", "secret"):
                with pytest.raises(ToolError, match="允许读取"):
                    await client.call_tool("get_file_info", {"file": fid})
            await client.call_tool("create_document", {"name": "write still works", "content": "new"})
