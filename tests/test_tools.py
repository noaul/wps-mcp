import json

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from wps_mcp.kdocs import KdocsClient
from wps_mcp.tools import Gateway, register_tools


def build(settings):
    mcp = FastMCP("test")
    client = KdocsClient(settings.kdocs_token.get_secret_value(), cli=settings.kdocs_cli)
    register_tools(mcp, Gateway(settings, client))
    return mcp


def payload(result):
    if result.structured_content is not None:
        sc = result.structured_content
        return sc.get("result", sc)
    return json.loads(result.content[0].text)


@pytest.fixture
def seeded(fake_cli):
    fake_cli.seed({
        "ai": {"id": "ai", "name": "AI工作区", "parent_id": "0"},
        "doc": {"id": "doc", "name": "周报.docx", "parent_id": "ai", "paragraphs": ["第一段", "第二段 旧词"]},
        "xls": {"id": "xls", "name": "台账.xlsx", "parent_id": "ai"},
        "otl": {"id": "otl", "name": "笔记.otl", "parent_id": "ai", "content": "# 笔记\n"},
        "secret": {"id": "secret", "name": "私密.docx", "parent_id": "0", "paragraphs": ["x"]},
    })
    return fake_cli


async def test_tool_annotations(make_settings):
    async with Client(build(make_settings())) as c:
        tools = {t.name: t for t in await c.list_tools()}
    assert {"search_files", "read_document", "create_document", "sheet_write_range", "kdocs_call", "kdocs_reference"} <= set(tools)
    for t in tools.values():
        ann = t.annotations
        assert ann is not None and ann.read_only_hint is not None and ann.destructive_hint is not None, t.name
    assert tools["read_document"].annotations.read_only_hint is True
    assert tools["kdocs_call"].annotations.destructive_hint is True
    assert tools["create_document"].annotations.read_only_hint is False


async def test_read_polls_pending(make_settings, seeded):
    seeded.seed({"otl": {"id": "otl", "name": "笔记.otl", "parent_id": "ai", "content": "A" * 5000}})
    async with Client(build(make_settings(max_read_chars=1000))) as c:
        out = payload(await c.call_tool("read_document", {"file": "otl", "max_chars": 1000}))
    assert out["page"]["next_offset"] == 1000 and out["page"]["total_chars"] == 5000
    assert len(out["data"]["content"]) == 1000
    reads = [x for x in seeded.state()["calls"] if x["tool"] == "drive.read_file"]
    assert reads[1]["params"]["task_id"] == "t1"


async def test_word_edit_flow(make_settings, seeded):
    async with Client(build(make_settings())) as c:
        paras = payload(await c.call_tool("word_get_paragraphs", {"file": "doc"}))
        assert [p["text"] for p in paras["paragraphs"]] == ["第一段", "第二段 旧词"]
        out = payload(await c.call_tool("word_set_paragraph", {"file": "doc", "paragraph_index": 1, "text": "新的第一段"}))
        assert out["readback"]["content"].startswith("新的第一段")
        await c.call_tool("word_replace_text", {"file": "doc", "find_text": "旧词", "replace_text": "新词"})
    assert seeded.state()["files"]["doc"]["paragraphs"] == ["新的第一段", "第二段 新词"]


async def test_sheet_write_and_append(make_settings, seeded):
    async with Client(build(make_settings())) as c:
        out = payload(await c.call_tool("sheet_write_range", {"file": "xls", "start_cell": "A1", "values": [["姓名", "部门"], ["张三", "研发"]]}))
        assert out["readback"] == [["姓名", "部门"], ["张三", "研发"]]
        assert out["range"] == "A1:B2"
        out = payload(await c.call_tool("sheet_append_rows", {"file": "xls", "rows": [["李四", "产品"]]}))
        assert out["range"] == "A3:B3"
        grid = payload(await c.call_tool("sheet_read_range", {"file": "xls", "range": "A1:B3"}))
    assert grid["values"][2] == ["李四", "产品"]


async def test_create_and_smart_doc(make_settings, seeded):
    async with Client(build(make_settings())) as c:
        created = payload(await c.call_tool("create_document", {"name": "会议纪要", "content": "# 会议\n- 要点", "folder_id": "ai"}))
        assert created["link_url"].startswith("https://www.kdocs.cn/l/")
        await c.call_tool("smart_doc_insert", {"file": "otl", "content": "新增一节"})
    call = [x for x in seeded.state()["calls"] if x["tool"] == "drive.create_file_with_content"][0]
    assert call["params"]["file_extension"] == "otl" and call["params"]["on_name_conflict"] == "rename"
    assert seeded.state()["files"]["otl"]["content"].endswith("新增一节")


async def test_write_roots_enforced(make_settings, seeded):
    async with Client(build(make_settings(write_root_folder_ids="ai"))) as c:
        with pytest.raises(ToolError, match="安全策略"):
            await c.call_tool("word_replace_text", {"file": "secret", "find_text": "x", "replace_text": "y"})
        await c.call_tool("create_document", {"name": "默认目录", "content": "hi"})
        # reading outside the write roots is still allowed
        await c.call_tool("word_get_paragraphs", {"file": "secret"})
    created = [x for x in seeded.state()["calls"] if x["tool"] == "drive.create_file_with_content"][0]
    assert created["params"]["parent_id"] == "ai"


async def test_generic_call_policy(make_settings, seeded):
    async with Client(build(make_settings())) as c:
        with pytest.raises(ToolError, match="不可逆"):
            await c.call_tool("kdocs_call", {"tool": "otl.block_delete", "params": {"file_id": "otl"}})
        with pytest.raises(ToolError, match="公开分享"):
            await c.call_tool("kdocs_call", {"tool": "drive.share_file", "params": {"file_id": "otl", "scope": "anyone"}})
        with pytest.raises(ToolError):
            await c.call_tool("kdocs_call", {"tool": "../../bin/sh", "params": {}})
        out = payload(await c.call_tool("kdocs_call", {"tool": "wps.texts.font", "params": {"file_id": "doc"}}))
        assert out == {"echo": "wps.texts.font"}
    assert all(x["tool"] != "otl.block_delete" for x in seeded.state()["calls"])


async def test_reference_tool(make_settings):
    async with Client(build(make_settings())) as c:
        assert "kdocs skill" in (await c.call_tool("kdocs_reference", {})).content[0].text
        assert "sheet reference" in (await c.call_tool("kdocs_reference", {"path": "references/sheet.md"})).content[0].text
        listing = (await c.call_tool("kdocs_reference", {"path": "references"})).content[0].text
        assert "references/sheet.md" in listing
        with pytest.raises(ToolError, match="越界"):
            await c.call_tool("kdocs_reference", {"path": "../conftest.py"})


async def test_audit_log_has_no_content(make_settings, seeded):
    settings = make_settings()
    async with Client(build(settings)) as c:
        await c.call_tool("create_document", {"name": "机密", "content": "绝密正文内容"})
    log = (settings.data_dir / "audit.jsonl").read_text(encoding="utf-8")
    assert "drive.create_file_with_content" in log
    assert "绝密正文内容" not in log and "good-token" not in log


async def test_expired_token_message(make_settings, seeded):
    async with Client(build(make_settings(kdocs_token="stale"))) as c:
        with pytest.raises(ToolError, match="400006"):
            await c.call_tool("list_recent", {})
