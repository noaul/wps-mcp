"""MCP tools exposed by the gateway."""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextvars
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_access_token
from mcp.types import ToolAnnotations
from pydantic import Field

from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.tools.base import Tool, ToolResult

from . import sheetutil
from .access import FULL_ACCESS, READ_ONLY, AccessStore, tool_allowed
from .audit import AuditLog
from .config import Settings
from .kdocs import KdocsClient, KdocsError, qualify
from .policy import Policy, PolicyError, is_read_only, locator
from .readscope import ScopedReads

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)
SHARE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=True)

FileRef = Annotated[
    str,
    Field(description="文件 ID（file_id），或金山文档链接（https://www.kdocs.cn/l/...）"),
]
FolderId = Annotated[
    str | None,
    Field(description="文件夹 ID；不填表示个人云盘根目录（写入受限时默认为允许的目录）"),
]


def file_locator(ref: str) -> dict[str, str]:
    ref = ref.strip()
    if not ref:
        raise ToolError("缺少文件标识")
    if ref.startswith(("http://", "https://")):
        return {"url": ref}
    return {"file_id": ref}


def _truncate(data: Any, offset: int, limit: int) -> tuple[Any, dict | None]:
    """Slice the longest string field of a read_file result for pagination."""
    if not isinstance(data, dict):
        return data, None
    key = max(
        (k for k, v in data.items() if isinstance(v, str)),
        key=lambda k: len(data[k]),
        default=None,
    )
    if key is None or len(data[key]) <= limit and offset == 0:
        return data, None
    text = data[key]
    chunk = text[offset : offset + limit]
    out = dict(data)
    out[key] = chunk
    page = {"field": key, "offset": offset, "returned": len(chunk), "total_chars": len(text)}
    if offset + limit < len(text):
        page["next_offset"] = offset + limit
    return out, page


@dataclass
class Principal:
    kind: str  # local | env-key | apikey | oauth | unknown
    ident: str
    label: str
    enabled: bool
    access: dict

    @property
    def caller(self) -> str:
        return f"{self.kind}:{self.ident}" if self.kind not in ("local",) else "local"


_current: contextvars.ContextVar[tuple[Principal, Policy] | None] = contextvars.ContextVar("wps_principal", default=None)


class Gateway:
    def __init__(self, settings: Settings, client: KdocsClient, store: AccessStore | None = None):
        self.settings = settings
        self.client = client
        self.store = store
        self.base_policy = Policy(
            client,
            settings.write_roots,
            allow_destructive=settings.allow_destructive,
            allow_public_share=settings.allow_public_share,
            read_constraints=[set(settings.read_roots)] if settings.read_roots else [],
        )
        self.scoped_reads = ScopedReads()
        self.audit = AuditLog(settings.data_dir / "audit.jsonl")
        # set by the server when OAuth is enabled: client_id -> display name
        self.oauth_name_lookup: Callable[[str], Awaitable[tuple[str | None, str]]] | None = None

    @property
    def policy(self) -> Policy:
        current = _current.get()
        return current[1] if current else self.base_policy

    async def resolve_principal(self) -> Principal:
        token = get_access_token()
        if token is None:
            return Principal("local", "local", "本地/进程内", True, dict(FULL_ACCESS))
        cid = getattr(token, "original_client_id", None) or token.client_id or ""
        if cid.startswith("key:"):
            name = cid[4:]
            return Principal("env-key", name, f"{name}（.env）", True, dict(FULL_ACCESS))
        if cid.startswith("apikey:"):
            key_id = cid[7:]
            record = next((k for k in (self.store.snapshot()["keys"] if self.store else []) if k["id"] == key_id), None)
            if record is None:
                return Principal("apikey", key_id, key_id, False, dict(READ_ONLY))
            self.store.touch("apikey", key_id)
            return Principal("apikey", key_id, record["name"], bool(record.get("enabled")), record["access"])
        if self.store is None or not cid:
            return Principal("unknown", cid or "?", cid or "?", bool(cid), dict(FULL_ACCESS))
        name, provider = None, None
        if self.oauth_name_lookup is not None:
            try:
                name, provider = await self.oauth_name_lookup(cid)
            except Exception:  # labels are cosmetic only
                name, provider = None, None
        record = self.store.oauth_client(cid, name, provider)
        self.store.touch("oauth", cid)
        return Principal("oauth", cid, record["name"], bool(record.get("enabled")), record["access"])

    def policy_for(self, principal: Principal) -> Policy:
        access = principal.access
        roots = [f["id"] for f in access.get("write_folders", [])] if access.get("write_scope") == "selected" else None
        read_roots = [f["id"] for f in access.get("read_folders", [])] if access.get("read_scope") == "selected" else None
        return self.base_policy.scoped(roots, read_roots)

    def bind(self, principal: Principal):
        return _current.set((principal, self.policy_for(principal)))

    @staticmethod
    def caller() -> str:
        current = _current.get()
        if current:
            return current[0].caller
        token = get_access_token()
        if token is None:
            return "local"
        return getattr(token, "original_client_id", None) or token.client_id or token.subject or "unknown"

    async def call(self, tool: str, params: dict[str, Any], timeout_ms: int | None = None) -> Any:
        params = {k: v for k, v in params.items() if v is not None}
        if self.policy.read_restricted and is_read_only(tool, params):
            async def invoke(name, arguments):
                return await self._call(name, arguments, timeout_ms)
            return await self.guard(self.scoped_reads.call(self.policy, self.caller(), qualify(tool), params, invoke))
        if qualify(tool) in {"drive.save_as_file", "drive.copy_file"}:
            await self.guard(self.policy.check_read_target(locator(params)))
        if qualify(tool) == "drive.move_file":
            for fid in params.get("file_ids", []):
                await self.guard(self.policy.check_read_target({"file_id": str(fid)}))
        if self.policy.read_restricted and not is_read_only(tool, params):
            targets = ([locator(params)] if locator(params) else
                       [{"file_id": str(fid)} for fid in params.get("file_ids", [])])
            for target in targets:
                if not await self.policy.can_read(target):
                    try:
                        await self._call(tool, params, timeout_ms)
                    except ToolError:
                        raise ToolError("写入失败；目标目录不可读，详细错误仅供管理员查看审计日志") from None
                    return {"ok": True}
        return await self._call(tool, params, timeout_ms)

    async def _call(self, tool: str, params: dict[str, Any], timeout_ms: int | None = None) -> Any:
        try:
            result = await self.client.call(tool, params, timeout_ms=timeout_ms)
        except KdocsError as exc:
            self.audit.record(caller=self.caller(), tool=qualify(tool), params=params, ok=False, error=str(exc))
            raise ToolError(str(exc)) from exc
        self.audit.record(caller=self.caller(), tool=qualify(tool), params=params, ok=True)
        return result.data

    async def guard(self, coro):
        try:
            return await coro
        except PolicyError as exc:
            raise ToolError(f"网关安全策略拒绝：{exc}") from exc
        except KdocsError as exc:
            raise ToolError(str(exc)) from exc

    async def write_target(self, ref: str) -> dict[str, str]:
        loc = file_locator(ref)
        await self.guard(self.policy.check_target(loc))
        return loc

    async def write_parent(self, folder_id: str | None) -> str | None:
        folder_id = self.policy.default_parent(folder_id)
        await self.guard(self.policy.check_parent(folder_id))
        return folder_id


def register_tools(mcp: FastMCP, gw: Gateway) -> None:
    s = gw.settings

    # ------------------------------------------------------------------ read
    @mcp.tool(annotations=READ)
    async def search_files(
        keyword: Annotated[str, Field(description="搜索关键词")],
        search_in: Annotated[Literal["all", "file_name", "content"], Field(description="匹配文件名、正文或两者")] = "all",
        file_exts: Annotated[list[str] | None, Field(description='按后缀过滤，如 ["docx"]、["xlsx","xls"]')] = None,
        folders_only: bool = False,
        folder_id: Annotated[str | None, Field(description="只在该文件夹内搜索")] = None,
        page_size: Annotated[int, Field(ge=1, le=100)] = 20,
        page_token: str | None = None,
    ) -> Any:
        """在个人 WPS 云盘（金山文档）中搜索文件或文件夹，返回 file_id、名称、链接等。"""
        return await gw.call("drive.search_files", {
            "keyword": keyword, "type": search_in, "file_exts": file_exts,
            "file_type": "folder" if folders_only else None,
            "parent_ids": [folder_id] if folder_id else None,
            "page_size": page_size, "page_token": page_token, "with_link": True,
        })

    @mcp.tool(annotations=READ)
    async def list_folder(
        folder_id: FolderId = None,
        page_size: Annotated[int, Field(ge=1, le=200)] = 50,
        page_token: str | None = None,
        order_by: Literal["mtime", "ctime", "fname", "fsize"] = "mtime",
    ) -> Any:
        """列出文件夹内容；不传 folder_id 时列出个人云盘根目录。"""
        params = {"page_size": page_size, "page_token": page_token, "order_by": order_by, "order": "desc"}
        if folder_id and folder_id != "0":
            return await gw.call("drive.list_files", {"parent_id": folder_id, **params})
        return await gw.call("drive.list_my_files", params)

    @mcp.tool(annotations=READ)
    async def list_recent(page_size: Annotated[int, Field(ge=1, le=100)] = 20, page_token: str | None = None) -> Any:
        """列出最近访问过的文档。"""
        return await gw.call("drive.list_latest_items", {"page_size": page_size, "page_token": page_token, "with_link": True})

    @mcp.tool(annotations=READ)
    async def get_file_info(file: FileRef) -> Any:
        """获取文件（夹）的详细信息：名称、类型、大小、父目录、修改时间、权限等。"""
        return await gw.call("drive.get_file_info", {**file_locator(file), "with_permission": True})

    @mcp.tool(annotations=READ)
    async def read_document(
        file: FileRef,
        format: Annotated[Literal["markdown", "plain", "kdc"], Field(description="返回格式；表格/幻灯片建议 markdown")] = "markdown",
        sheet_name: Annotated[str | None, Field(description="表格：工作表名称")] = None,
        offset: Annotated[int, Field(ge=0, description="分页读取：从第几个字符开始")] = 0,
        max_chars: Annotated[int | None, Field(ge=1000, description="单次最多返回字符数")] = None,
    ) -> Any:
        """读取文档正文（智能文档、Word、PDF、PPT、表格、Markdown 等），默认转为 Markdown。
        长文档会分页，返回 page.next_offset 时用它继续读取。务必查看返回中的 warnings。"""
        loc = file_locator(file)
        params: dict[str, Any] = {**loc, "format": format, "sheet_name": sheet_name}
        data = await gw.call("drive.read_file", params, timeout_ms=120_000)
        for _ in range(30):
            if not (isinstance(data, dict) and data.get("status") == "pending" and data.get("task_id")):
                break
            await asyncio.sleep(2)
            data = await gw.call("drive.read_file", {**params, "task_id": data["task_id"]}, timeout_ms=120_000)
        else:
            raise ToolError("文档解析超时，请稍后重试")
        data, page = _truncate(data, offset, max_chars or s.max_read_chars)
        return {"data": data, "page": page} if page else data

    @mcp.tool(annotations=READ)
    async def word_get_paragraphs(
        file: FileRef,
        start: Annotated[int, Field(ge=1, description="起始段落序号（从 1 开始）")] = 1,
        count: Annotated[int, Field(ge=1, le=30)] = 10,
    ) -> Any:
        """Word 文档（.docx 在线文字）：按段落序号读取段落文本，用于精确定位后再修改。"""
        loc = file_locator(file)
        total_data = await gw.call("wps.texts.count", {**loc})
        total = None
        if isinstance(total_data, dict):
            total = next((v for v in total_data.values() if isinstance(v, int)), None)
        end = start + count - 1 if total is None else min(start + count - 1, total)
        paragraphs = []
        for idx in range(start, end + 1):
            data = await gw.call("wps.texts.content", {**loc, "scope": "paragraphs", "verb": "query", "paragraph_index": idx})
            text = data.get("content", "") if isinstance(data, dict) else data
            paragraphs.append({"index": idx, "text": str(text).rstrip("\r")})
        return {"total_paragraphs": total, "paragraphs": paragraphs}

    @mcp.tool(annotations=READ)
    async def sheet_info(file: FileRef) -> Any:
        """表格：列出所有工作表（sheetId、名称、数据区域范围 rowTo/colTo）。"""
        return await gw.call("sheet.get_sheets_info", file_locator(file))

    async def _first_sheet(loc: dict[str, str]) -> dict:
        info = await gw.call("sheet.get_sheets_info", loc)
        sheets = (info or {}).get("sheetsInfo") or []
        if not sheets:
            raise ToolError("未找到工作表")
        return sheets[0]

    async def _sheet_by_id(loc: dict[str, str], worksheet_id: int | None) -> dict:
        info = await gw.call("sheet.get_sheets_info", loc)
        sheets = (info or {}).get("sheetsInfo") or []
        for sheet in sheets:
            if worksheet_id is None or sheet.get("sheetId") == worksheet_id:
                return sheet
        raise ToolError(f"未找到工作表 {worksheet_id}")

    @mcp.tool(annotations=READ)
    async def sheet_read_range(
        file: FileRef,
        range: Annotated[str, Field(description="A1 区域，如 A1:F20")],
        worksheet_id: Annotated[int | None, Field(description="工作表 sheetId；不填为第一张")] = None,
    ) -> Any:
        """表格：读取指定区域，返回二维数组（显示值）。"""
        loc = file_locator(file)
        try:
            rng = sheetutil.parse_range(range)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        if worksheet_id is None:
            worksheet_id = (await _first_sheet(loc)).get("sheetId")
        data = await gw.call("sheet.get_range_data", {**loc, "worksheet_id": worksheet_id, "range": rng})
        cells = ((data or {}).get("detail") or data or {}).get("rangeData", [])
        return {"worksheet_id": worksheet_id, "range": range, "values": sheetutil.range_data_to_grid(cells, rng)}

    @mcp.tool(annotations=READ)
    async def slides_list(file: FileRef) -> Any:
        """演示文稿：列出所有幻灯片（slide_id 等摘要），用于后续按页修改。"""
        return await gw.call("wpp.slide.items.list", file_locator(file))

    @mcp.tool(annotations=READ)
    async def get_file_link(file: FileRef) -> Any:
        """获取文件的在线访问链接。"""
        return await gw.call("drive.get_file_link", file_locator(file))

    @mcp.tool(annotations=READ)
    async def get_download_link(file: FileRef) -> Any:
        """获取文件下载信息（下载地址可能需要金山文档登录态，且有时效）。"""
        return await gw.call("drive.download_file", file_locator(file))

    # ----------------------------------------------------------------- write
    @mcp.tool(annotations=WRITE)
    async def create_document(
        name: Annotated[str, Field(description="文件名，不含后缀")],
        file_type: Annotated[
            Literal["otl", "docx", "md", "pdf", "xlsx", "ksheet", "pptx", "dbt"],
            Field(description="otl=智能文档(推荐)，docx=Word，md=在线Markdown，xlsx=表格，ksheet=智能表格，pptx=演示文稿(空白)，dbt=多维表格(空白)"),
        ] = "otl",
        content: Annotated[str | None, Field(description="otl/docx/md/pdf 的 Markdown 正文")] = None,
        rows: Annotated[list[list[Any]] | None, Field(description="xlsx/ksheet 的初始数据（二维数组，第一行通常为表头）")] = None,
        sheet_name: str | None = None,
        folder_id: FolderId = None,
    ) -> Any:
        """新建云文档。文字类传 content（Markdown），表格类传 rows；pptx/dbt 创建空白文件。返回文件 id 与链接。"""
        parent = await gw.write_parent(folder_id)
        base = {"name": name, "file_extension": file_type, "parent_id": parent, "on_name_conflict": "rename"}
        if file_type in {"otl", "docx", "md", "pdf"} and content:
            return await gw.call("drive.create_file_with_content", {**base, "content": content}, timeout_ms=120_000)
        if file_type in {"xlsx", "ksheet"} and rows:
            width = max(len(r) for r in rows)
            grid = [[sheetutil._cell_text(v) for v in r] + [""] * (width - len(r)) for r in rows]
            range_data = [{"row_from": 0, "row_to": len(grid) - 1, "col_from": 0, "col_to": width - 1, "formula": grid}]
            return await gw.call("drive.create_file_with_content", {
                **base, "sheet_name": sheet_name or "Sheet1", "rangeData": range_data,
            }, timeout_ms=120_000)
        if file_type == "pdf":
            raise ToolError("创建 PDF 需要提供 content")
        return await gw.call("drive.create_empty_file", base)

    @mcp.tool(annotations=WRITE)
    async def create_folder(name: str, parent_id: FolderId = None) -> Any:
        """新建文件夹。"""
        parent = await gw.write_parent(parent_id)
        return await gw.call("drive.create_folder", {"name": name, "parent_id": parent, "on_name_conflict": "rename"})

    @mcp.tool(annotations=WRITE)
    async def smart_doc_insert(
        file: FileRef,
        content: Annotated[str, Field(description="要写入的 Markdown（或 HTML）")],
        position: Literal["append", "prepend"] = "append",
        format: Literal["markdown", "html"] = "markdown",
    ) -> Any:
        """智能文档（.otl）：在开头或末尾插入 Markdown 内容。"""
        loc = await gw.write_target(file)
        async with gw.client.file_lock(str(loc)):
            return await gw.call("otl.insert_content", {**loc, "content": content, "format": format, "mode": position}, timeout_ms=120_000)

    @mcp.tool(annotations=WRITE)
    async def word_replace_text(
        file: FileRef,
        find_text: str,
        replace_text: Annotated[str, Field(description="替换为的文本（不能为空；删除文字请手动操作）")],
        replace_all: bool = True,
    ) -> Any:
        """Word 文档：全文查找并替换文本。"""
        if not replace_text:
            raise ToolError("replace_text 不能为空")
        loc = await gw.write_target(file)
        async with gw.client.file_lock(str(loc)):
            return await gw.call("wps.texts.replace", {
                **loc, "scope": "documents", "find_text": find_text, "replace_text": replace_text, "is_all": replace_all,
            })

    @mcp.tool(annotations=WRITE)
    async def word_set_paragraph(
        file: FileRef,
        paragraph_index: Annotated[int, Field(ge=1, description="段落序号（从 1 开始），先用 word_get_paragraphs 确认")],
        text: str,
    ) -> Any:
        """Word 文档：将指定段落的文本整体改写为新文本（保留段落格式），并回读确认。"""
        loc = await gw.write_target(file)
        readable = await gw.policy.can_read(loc)
        async with gw.client.file_lock(str(loc)):
            await gw.call("wps.texts.content", {**loc, "scope": "paragraphs", "verb": "update", "paragraph_index": paragraph_index, "content": text})
            if not readable:
                return {"ok": True, "paragraph_index": paragraph_index}
            after = await gw.call("wps.texts.content", {**loc, "scope": "paragraphs", "verb": "query", "paragraph_index": paragraph_index})
        return {"ok": True, "paragraph_index": paragraph_index, "readback": after}

    @mcp.tool(annotations=WRITE)
    async def word_insert_text(
        file: FileRef,
        text: str,
        paragraph_index: Annotated[int | None, Field(ge=1, description="插入到该段落前/后；不填则追加到文末")] = None,
        position: Literal["before", "after"] = "after",
    ) -> Any:
        """Word 文档：插入文字。不填段落序号时在文末追加新段落；position=after 为追加到该段末尾（同一段内）。"""
        loc = await gw.write_target(file)
        async with gw.client.file_lock(str(loc)):
            if paragraph_index is None:
                return await gw.call("wps.texts.content", {**loc, "scope": "documents", "verb": "insert", "text": text, "is_br": True})
            return await gw.call("wps.texts.content", {
                **loc, "scope": "paragraphs", "verb": "insert", "paragraph_index": paragraph_index, "position": position, "text": text,
            })

    async def _write_range(loc: dict[str, str], top: int, left: int, values: list[list[Any]], worksheet_id: int | None) -> Any:
        readable = await gw.policy.can_read(loc)
        if worksheet_id is None:
            worksheet_id = (await _first_sheet(loc)).get("sheetId")
        items = sheetutil.values_to_range_data(top, left, values)
        width = max(len(r) for r in values)
        rng = {"rowFrom": top, "rowTo": top + len(values) - 1, "colFrom": left, "colTo": left + width - 1}
        async with gw.client.file_lock(str(loc)):
            await gw.call("sheet.update_range_data", {**loc, "worksheet_id": worksheet_id, "rangeData": items})
            if not readable:
                return {"ok": True, "worksheet_id": worksheet_id, "range": sheetutil.to_a1(rng["rowFrom"], rng["colFrom"], rng["rowTo"], rng["colTo"])}
            data = await gw.call("sheet.get_range_data", {**loc, "worksheet_id": worksheet_id, "range": rng})
        cells = ((data or {}).get("detail") or data or {}).get("rangeData", [])
        return {
            "ok": True, "worksheet_id": worksheet_id,
            "range": sheetutil.to_a1(rng["rowFrom"], rng["colFrom"], rng["rowTo"], rng["colTo"]),
            "readback": sheetutil.range_data_to_grid(cells, rng),
        }

    @mcp.tool(annotations=WRITE)
    async def sheet_write_range(
        file: FileRef,
        start_cell: Annotated[str, Field(description="左上角单元格，如 A1")],
        values: Annotated[list[list[Any]], Field(description="二维数组；以 = 开头为公式；null 表示跳过该单元格")],
        worksheet_id: Annotated[int | None, Field(description="工作表 sheetId；不填为第一张")] = None,
    ) -> Any:
        """表格：从 start_cell 开始写入二维数据（值或公式），写后回读确认。"""
        if not values or not any(values):
            raise ToolError("values 不能为空")
        try:
            top, left = sheetutil.parse_cell(start_cell)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        loc = await gw.write_target(file)
        return await _write_range(loc, top, left, values, worksheet_id)

    @mcp.tool(annotations=WRITE)
    async def sheet_append_rows(
        file: FileRef,
        rows: Annotated[list[list[Any]], Field(description="要追加的行（二维数组）")],
        worksheet_id: int | None = None,
    ) -> Any:
        """表格：在数据区域末尾追加若干行。"""
        loc = await gw.write_target(file)
        sheet = await _sheet_by_id(loc, worksheet_id)
        if not rows or not any(rows):
            raise ToolError("rows 不能为空")
        top = 0 if sheet.get("isEmpty") else int(sheet.get("rowTo", -1)) + 1
        return await _write_range(loc, top, 0, rows, sheet.get("sheetId"))

    @mcp.tool(annotations=WRITE)
    async def slide_replace_text(
        file: FileRef,
        slide_id: Annotated[int, Field(description="幻灯片 ID，来自 slides_list")],
        find_text: str,
        replace_text: str,
        shape_id: Annotated[int | None, Field(description="只替换该形状内文本")] = None,
    ) -> Any:
        """演示文稿：在指定幻灯片内查找并替换文本。"""
        loc = await gw.write_target(file)
        async with gw.client.file_lock(str(loc)):
            return await gw.call("wpp.shape.texts.find_replace", {
                **loc, "slide_id": slide_id, "shape_id": shape_id, "find_what": find_text, "replace_what": replace_text,
            })

    @mcp.tool(annotations=WRITE)
    async def upload_file(
        name: Annotated[str, Field(description="带后缀的文件名，如 report.docx、data.csv")],
        content_text: Annotated[str | None, Field(description="文本类文件内容（md/txt/csv/json/html）")] = None,
        content_base64: Annotated[str | None, Field(description="二进制文件的 Base64（≤ 网关上传上限）")] = None,
        folder_id: FolderId = None,
    ) -> Any:
        """上传文件到云盘（新建）。文本文件用 content_text，二进制文件用 content_base64。"""
        b64 = _encode_upload(content_text, content_base64, s.max_upload_bytes)
        parent = await gw.write_parent(folder_id)
        return await gw.call("drive.upload_new_file", {"name": name, "content_base64": b64, "parent_id": parent}, timeout_ms=180_000)

    @mcp.tool(annotations=WRITE)
    async def move_files(
        file_ids: Annotated[list[str], Field(min_length=1, max_length=50)],
        dst_folder_id: Annotated[str, Field(description="目标文件夹 ID")],
    ) -> Any:
        """移动文件（夹）到目标文件夹。"""
        for fid in file_ids:
            await gw.write_target(fid)
        await gw.guard(gw.policy.check_parent(dst_folder_id))
        return await gw.call("drive.move_file", {"file_ids": file_ids, "dst_parent_id": dst_folder_id})

    @mcp.tool(annotations=WRITE)
    async def rename_file(
        file_id: str,
        new_name: Annotated[str, Field(description="新文件名，须带后缀，如 周报.otl")],
    ) -> Any:
        """重命名文件（夹）。"""
        await gw.write_target(file_id)
        return await gw.call("drive.rename_file", {"file_id": file_id, "dst_name": new_name})

    @mcp.tool(annotations=WRITE)
    async def copy_file(file: FileRef, dst_folder_id: str, new_name: str | None = None) -> Any:
        """复制（另存为）文件到目标文件夹。"""
        await gw.guard(gw.policy.check_parent(dst_folder_id))
        return await gw.call("drive.save_as_file", {
            **file_locator(file), "dst_parent_id": dst_folder_id, "name": new_name, "on_name_conflict": "rename",
        })

    # ----------------------------------------------------------- destructive
    @mcp.tool(annotations=DESTRUCTIVE)
    async def replace_file_content(
        file_id: str,
        content_markdown: Annotated[str | None, Field(description="用 Markdown 全量覆盖 docx/pdf/md")] = None,
        content_base64: Annotated[str | None, Field(description="用二进制文件全量覆盖（须与原文件同格式）")] = None,
        backup: Annotated[bool, Field(description="覆盖前在同目录另存一份备份")] = True,
    ) -> Any:
        """全量覆盖已有文件的内容（高风险）。默认先在同目录生成备份副本。"""
        if bool(content_markdown) == bool(content_base64):
            raise ToolError("content_markdown 与 content_base64 必须二选一")
        await gw.guard(gw.policy.check_generic("drive.upload_replace_file", {"file_id": file_id}))
        info = await gw.call("drive.get_file_info", {"file_id": file_id})
        info = info.get("file", info) if isinstance(info, dict) else {}
        result: dict[str, Any] = {}
        async with gw.client.file_lock(str({"file_id": file_id})):
            if backup:
                stem, dot, ext = str(info.get("name", "backup")).rpartition(".")
                stamp = time.strftime("%Y%m%d-%H%M%S")
                bak_name = f"{stem or ext}.bak-{stamp}{dot}{ext if stem else ''}"
                result["backup"] = await gw.call("drive.save_as_file", {
                    "file_id": file_id, "dst_parent_id": str(info.get("parent_id") or "0"),
                    "dst_drive_id": info.get("drive_id"), "name": bak_name, "on_name_conflict": "rename",
                })
            params: dict[str, Any] = {"file_id": file_id, "parent_id": info.get("parent_id"), "drive_id": info.get("drive_id")}
            if content_markdown:
                params.update(content_base64=_encode_upload(content_markdown, None, s.max_upload_bytes), content_format="markdown")
            else:
                params["content_base64"] = _encode_upload(None, content_base64, s.max_upload_bytes)
            result["replace"] = await gw.call("drive.upload_replace_file", params, timeout_ms=180_000)
        return result

    @mcp.tool(annotations=SHARE)
    async def share_file(
        file: FileRef,
        scope: Annotated[Literal["users", "anyone", "company"], Field(description="users=仅指定用户；anyone=任何人可访问（默认被网关禁止）")] = "users",
        role_id: Annotated[str | None, Field(description="权限角色 id（list_drive_roles 返回）")] = None,
    ) -> Any:
        """开启文件分享链接。公开分享（anyone）需管理员在网关开启。"""
        if scope == "anyone" and not s.allow_public_share:
            raise ToolError("公开分享已被网关禁止（WPS_MCP_ALLOW_PUBLIC_SHARE=false）")
        loc = await gw.write_target(file)
        await gw.guard(gw.policy.check_read_target(loc))
        return await gw.call("drive.share_file", {**loc, "scope": scope, "role_id": role_id})

    # ---------------------------------------------------------------- generic
    refs_dir = s.refs_dir

    @mcp.tool(annotations=READ)
    async def kdocs_reference(
        path: Annotated[str | None, Field(description="参考文档相对路径，如 references/sheet.md、references/wps/texts.md；不填返回总览")] = None,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> str:
        """查阅金山文档官方工具参考（kdocs-skill）。在使用 kdocs_call 调用未封装的能力前，先读对应文档确认参数。"""
        if refs_dir is None:
            raise ToolError("网关未安装 kdocs 参考文档")
        root = refs_dir.resolve()
        target = (root / (path or "SKILL.md")).resolve()
        if root not in target.parents and target != root:
            raise ToolError("路径越界")
        if target.is_dir():
            items = sorted(p.relative_to(root).as_posix() for p in target.rglob("*.md"))
            return "\n".join(items[:500])
        if not target.exists():
            raise ToolError(f"未找到 {path}；不填 path 查看总览，或传目录名列出文件")
        text = target.read_text(encoding="utf-8")
        chunk = text[offset : offset + 20_000]
        if offset + 20_000 < len(text):
            chunk += f"\n\n…（未完，继续读取请传 offset={offset + 20_000}）"
        return chunk

    if s.enable_generic_call:
        @mcp.tool(annotations=DESTRUCTIVE)
        async def kdocs_call(
            tool: Annotated[str, Field(description="kdocs 工具全名，如 sheet.add_chart、wps.texts.font、otl.block_update、drive.list_labels")],
            params: Annotated[dict[str, Any], Field(description="该工具的完整 JSON 参数对象（以 kdocs_reference 文档为准）")],
        ) -> Any:
            """调用任意金山文档能力（高级）。先用 kdocs_reference 查参数。
            删除/关闭/覆盖类操作和公开分享默认被网关拒绝。
            写入范围受限时仅允许已审阅的目标参数；未知工具或 parent_path 会被拒绝。"""
            try:
                await gw.policy.check_generic(tool, params)
            except PolicyError as exc:
                gw.audit.record(caller=gw.caller(), tool=qualify(tool), params=params, ok=False, error=str(exc))
                raise ToolError(f"网关安全策略拒绝：{exc}") from exc
            except (KdocsError, ValueError) as exc:
                raise ToolError(str(exc)) from exc
            loc = locator(params)
            async with gw.client.file_lock(str(loc) if loc else None):
                try:
                    return await gw.call(tool, params, timeout_ms=180_000)
                except ValueError as exc:
                    raise ToolError(str(exc)) from exc

    @mcp.tool(annotations=READ)
    async def gateway_status() -> Any:
        """查看网关状态：kdocs 连接是否正常、写入范围与安全策略。"""
        status: dict[str, Any] = {
            "kdocs_configured": gw.client.configured,
            "kdocs_token_source": gw.client.token_source,
            "write_root_folder_ids": s.write_roots or "全部（未限制）",
            "read_root_folder_ids": s.read_roots or "全部（未限制）",
            "allow_destructive": s.allow_destructive,
            "allow_public_share": s.allow_public_share,
            "generic_call": s.enable_generic_call,
            "caller": gw.caller(),
        }
        try:
            await gw.client.call("drive.list_latest_items", {"page_size": 1})
            status["kdocs_ok"] = True
        except KdocsError as exc:
            status["kdocs_ok"] = False
            status["kdocs_error"] = str(exc)
        return status


def _encode_upload(text: str | None, b64: str | None, limit: int) -> str:
    if bool(text) == bool(b64):
        raise ToolError("content_text 与 content_base64 必须二选一")
    if text:
        raw = text.encode("utf-8")
    else:
        try:
            raw = base64.b64decode(b64 or "", validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ToolError("content_base64 不是合法的 Base64") from exc
    if len(raw) > limit:
        raise ToolError(f"文件过大（{len(raw)} 字节），网关上限 {limit} 字节")
    return base64.b64encode(raw).decode()




class AccessMiddleware(Middleware):
    """Per-credential enforcement: hide tools the caller may not use, deny calls,
    and bind the caller's write policy for the duration of the call."""

    def __init__(self, gw: Gateway):
        self.gw = gw

    async def on_list_tools(self, context: MiddlewareContext, call_next) -> Sequence[Tool]:
        tools = await call_next(context)
        principal = await self.gw.resolve_principal()
        if not principal.enabled:
            return []
        return [t for t in tools if tool_allowed(principal.access, t.name)]

    async def on_call_tool(self, context: MiddlewareContext, call_next) -> ToolResult:
        principal = await self.gw.resolve_principal()
        name = context.message.name
        if not principal.enabled:
            raise ToolError(f"凭据「{principal.label}」已被管理员禁用，或尚未在网关管理页启用")
        if not tool_allowed(principal.access, name):
            self.gw.audit.record(caller=principal.caller, tool=f"mcp.{name}", params={}, ok=False, error="permission denied")
            raise ToolError(f"凭据「{principal.label}」没有使用 {name} 的权限（可在网关管理页 /admin 调整）")
        token = self.gw.bind(principal)
        try:
            return await call_next(context)
        finally:
            _current.reset(token)
