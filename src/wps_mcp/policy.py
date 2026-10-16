"""Safety policy: which kdocs operations the gateway lets a model perform."""

from __future__ import annotations

import re
import time
from typing import Any

from .kdocs import KdocsClient, KdocsError, build_command, qualify

# Irreversible tools listed in the kdocs SKILL.md, plus anything whose last
# segment says delete/remove/close/clear/cancel.
_DESTRUCTIVE_NAME = re.compile(
    r"(^|[._])(delete|remove|close|clear|cancel|destroy|ungroup)([._]|$)"
)
# Only reviewed operations may bypass the write guard. Names and a caller's
# `verb=query` are not evidence that an arbitrary upstream operation is read-only.
_READ_TOOLS = {
    "drive.search_files", "drive.list_files", "drive.list_my_files",
    "drive.list_latest_items", "drive.get_file_info", "drive.read_file",
    "drive.get_file_link", "drive.download_file", "drive.list_drive_roles",
    "drive.get_share_info", "drive.list_file_versions", "drive.get_file_version_download",
    "drive.list_labels", "drive.list_star_items", "drive.list_document_comments",
    "drive.get_file_inline_comments",
    "sheet.get_sheets_info", "sheet.get_range_data",
    "sheet.get_filters", "sheet.get_chart_information", "sheet.get_pivot_tables",
    "wps.texts.count", "wpp.slide.items.list",
    "otl.block_query",
    "dbsheet.get_schema", "dbsheet.views_list", "dbsheet.list_records",
    "dbsheet.share_view_status", "dbsheet.share_get_link_info",
}
_QUERY_TOOLS = {"wps.texts.content"}
DISCOVERY_TOOLS = {"drive.search_files", "drive.list_files", "drive.list_my_files", "drive.list_latest_items"}
# Account/drive-wide responses cannot be authorized using a decoy file_id.
_READ_TARGET_TOOLS = _READ_TOOLS - DISCOVERY_TOOLS - {
    "drive.list_drive_roles", "drive.list_labels", "drive.list_star_items",
}

# A restricted generic call may only use a target shape whose semantics have
# been reviewed.  Unknown upstream tools are deliberately denied in this mode:
# a plausible ``file_id`` is not proof that the tool writes that file.
_CREATE_PARENT_TOOLS = {
    "drive.create_empty_file", "drive.create_file_with_content", "drive.create_folder",
    "drive.upload_new_file",
}
_MOVE_TOOL = "drive.move_file"
_COPY_TOOLS = {"drive.copy_file", "drive.save_as_file"}
_FILE_TARGET_TOOLS = {
    "drive.rename_file", "drive.upload_replace_file", "drive.upload_attachment",
    "drive.share_file", "drive.set_share_permission", "drive.cancel_share",
    "drive.create_document_comment", "drive.list_document_comments",
    "drive.get_file_inline_comments", "drive.get_file_link",
    "sheet.update_range_data", "sheet.range_data_batch_update", "sheet.delete_range_data",
    "sheet.add_row", "sheet.add_chart", "sheet.range_auto_fill", "sheet.update_chart",
    "sheet.create_pivot_table", "sheet.merge_range", "sheet.range_sort",
    "sheet.update_pivot_table", "sheet.update_pivot_field", "sheet.auto_fit",
    "sheet.insert_rows_cols", "sheet.set_range_width_height",
    "otl.insert_content", "otl.convert", "otl.block_insert", "otl.block_delete",
    "otl.block_update", "dbsheet.create_records", "dbsheet.update_records",
    "dbsheet.delete_records", "dbsheet.share_open_view", "dbsheet.share_update_permission",
    "wps.texts.content", "wps.texts.replace", "wps.texts.font",
    "wps.revisions.accept_by_author", "wpp.slide.items.update",
}


class PolicyError(Exception):
    pass


def is_destructive(tool: str, params: dict[str, Any]) -> bool:
    tool = qualify(tool)
    if _DESTRUCTIVE_NAME.search(tool.split(".", 1)[1]):
        return True
    if str(params.get("verb", "")).lower() == "delete":
        return True
    if str(params.get("on_name_conflict", "")).lower() in {"overwrite", "replace"}:
        return True
    if str(params.get("mode", "")).lower() == "replace" and tool == "otl.insert_content":
        return True
    if tool == "drive.upload_replace_file":
        return True
    # ``operation`` is also a perfectly valid user column name in dbsheet
    # records.  Only OTL block commands use a nested operation discriminator.
    if tool.startswith("otl."):
        return _nested_destructive(params.get("params"))
    return False


def _nested_destructive(value: Any) -> bool:
    if isinstance(value, list):
        return any(_nested_destructive(item) for item in value)
    if not isinstance(value, dict):
        return False
    operation = str(value.get("operation", "")).lower()
    if _DESTRUCTIVE_NAME.search(operation) or operation in {"overwrite", "replace"}:
        return True
    # Updating the document root replaces its entire contents.
    if operation == "update_content" and value.get("blockId") == "doc":
        return True
    return any(_nested_destructive(item) for item in value.values())


def is_read_only(tool: str, params: dict[str, Any]) -> bool:
    tool = qualify(tool)
    if "verb" in params:
        return tool in _QUERY_TOOLS and params["verb"] == "query"
    return tool in _READ_TOOLS


def is_public_share(tool: str, params: dict[str, Any]) -> bool:
    tool = qualify(tool)
    if tool in {"drive.share_file", "drive.set_share_permission"}:
        return str(params.get("scope", "")).lower() == "anyone"
    if tool in {"dbsheet.share_open_view", "dbsheet.share_update_permission"}:
        body = params.get("body")
        return isinstance(body, dict) and str(body.get("share_to", "")).lower() == "anyone"
    return False


def locator(params: dict[str, Any]) -> dict[str, str]:
    for key in ("file_id", "link_id", "url"):
        if params.get(key):
            return {key: str(params[key])}
    return {}


_PARENT_TTL = 300


class Policy:
    """Independent read/write guards, each intersecting global and credential roots."""

    def __init__(
        self,
        client: KdocsClient,
        write_roots: list[str],
        allow_destructive: bool,
        allow_public_share: bool,
        *,
        constraints: list[set[str]] | None = None,
        parent_cache: dict[str, tuple[float, str]] | None = None,
        read_constraints: list[set[str]] | None = None,
    ):
        self.client = client
        self.constraints = constraints if constraints is not None else ([set(write_roots)] if write_roots else [])
        self.allow_destructive = allow_destructive
        self.allow_public_share = allow_public_share
        self._parents = parent_cache if parent_cache is not None else {}
        self.read_constraints = read_constraints or []

    def scoped(self, extra_roots: list[str] | None, read_roots: list[str] | None = None) -> "Policy":
        """A policy with an additional (per-credential) root constraint."""
        constraints = list(self.constraints) + ([set(extra_roots)] if extra_roots else [])
        return Policy(self.client, [], self.allow_destructive, self.allow_public_share,
                      constraints=constraints, parent_cache=self._parents,
                      read_constraints=list(self.read_constraints) + ([set(read_roots)] if read_roots is not None else []))

    @property
    def read_restricted(self) -> bool:
        return bool(self.read_constraints)

    async def check_read_target(self, loc: dict[str, str]) -> str | None:
        if not self.read_restricted:
            return loc.get("file_id")
        if len(loc) != 1:
            raise PolicyError("读取受限模式下必须提供单一文件标识")
        try:
            file_id, info = await self.resolve_file_id(loc)
            chain = {file_id} | set(await self._chain(str(info.get("parent_id") or ""), fresh=True))
        except KdocsError:
            raise PolicyError("目标不在允许读取的目录内或无法确认权限") from None
        if not all(chain & roots for roots in self.read_constraints):
            raise PolicyError("目标不在允许读取的目录内")
        return file_id

    async def can_read(self, loc: dict[str, str]) -> bool:
        try:
            await self.check_read_target(loc)
            return True
        except PolicyError:
            return False

    async def check_read_operation(self, tool: str, params: dict[str, Any]) -> str | None:
        if not self.read_restricted:
            return
        if params.get("with_drive"):
            raise PolicyError("读取受限模式下不允许读取云盘级元数据（with_drive）")
        if tool in DISCOVERY_TOOLS:
            if tool == "drive.list_files":
                await self.check_read_target({"file_id": str(params.get("parent_id") or "0")})
            if tool == "drive.search_files" and params.get("parent_ids") is not None:
                parents = params["parent_ids"]
                if not isinstance(parents, list) or not parents:
                    raise PolicyError("parent_ids 必须是非空目录列表")
                for parent in parents:
                    await self.check_read_target({"file_id": str(parent)})
            return
        if tool not in _READ_TARGET_TOOLS and not (tool in _QUERY_TOOLS and params.get("verb") == "query"):
            raise PolicyError(f"{tool} 未纳入受限读取白名单")
        loc = {key: str(params[key]) for key in ("file_id", "link_id", "url") if params.get(key)}
        if any(params.get(key) for key in ("file_ids", "parent_id", "parent_path", "dst_parent_id")):
            raise PolicyError("读取受限模式下必须提供单一文件标识")
        return await self.check_read_target(loc)

    @property
    def restricted(self) -> bool:
        return bool(self.constraints)

    @property
    def write_roots(self) -> set[str]:
        """The narrowest root set (used for defaults and messages)."""
        return self.constraints[-1] if self.constraints else set()

    def default_parent(self, parent_id: str | None) -> str | None:
        if parent_id or not self.restricted:
            return parent_id
        return sorted(self.write_roots)[0]

    async def resolve_file_id(self, loc: dict[str, str]) -> tuple[str, dict[str, Any]]:
        res = await self.client.call("drive.get_file_info", dict(loc))
        info = res.data or {}
        if isinstance(info, dict) and "file" in info and isinstance(info["file"], dict):
            info = info["file"]
        file_id = str(info.get("id") or loc.get("file_id") or "")
        if not file_id:
            raise PolicyError("无法解析目标文件 id")
        if info.get("parent_id") is not None:
            self._parents[file_id] = (time.time(), str(info.get("parent_id")))
        return file_id, info

    async def _chain(self, folder_id: str | None, *, fresh: bool = False) -> list[str]:
        """folder_id followed by its ancestors (the drive root "0" excluded)."""
        chain: list[str] = []
        current = folder_id
        while current and current != "0" and current not in chain and len(chain) < 32:
            chain.append(current)
            cached = self._parents.get(current)
            if not fresh and cached and time.time() - cached[0] < _PARENT_TTL:
                current = cached[1]
                continue
            try:
                _, info = await self.resolve_file_id({"file_id": current})
            except KdocsError:
                break
            current = str(info.get("parent_id") or "")
        return chain

    def _satisfies(self, chain: set[str]) -> bool:
        return all(chain & roots for roots in self.constraints)

    async def check_parent(self, parent_id: str | None) -> None:
        if not self.restricted:
            return
        if not self._satisfies(set(await self._chain(parent_id))):
            raise PolicyError(
                f"目标目录 {parent_id or '(根目录)'} 不在允许写入的目录内：{sorted(self.write_roots)}"
            )

    async def check_target(self, loc: dict[str, str]) -> str | None:
        """Ensure an existing file may be modified; returns its file id if resolved."""
        if not self.restricted:
            return loc.get("file_id")
        if not loc:
            raise PolicyError("写入受限模式下必须提供 file_id / link_id / url")
        file_id, info = await self.resolve_file_id(loc)
        chain = {file_id} | set(await self._chain(str(info.get("parent_id") or "")))
        if not self._satisfies(chain):
            raise PolicyError(f"文件 {file_id} 不在允许写入的目录内")
        return file_id

    async def check_generic(self, tool: str, params: dict[str, Any]) -> bool:
        """Validate a pass-through call. Returns True when the call is read-only."""
        build_command(tool)
        tool = qualify(tool)
        if is_destructive(tool, params) and not self.allow_destructive:
            raise PolicyError(
                f"{qualify(tool)} 属于删除/覆盖类不可逆操作，网关默认禁止。"
                "如确需执行，请在 WPS 网页端手动操作，或由管理员开启 WPS_MCP_ALLOW_DESTRUCTIVE。"
            )
        if is_public_share(tool, params) and not self.allow_public_share:
            raise PolicyError("公开分享（scope=anyone）默认禁止；请使用 scope=users 或由管理员开启。")
        if is_read_only(tool, params):
            await self.check_read_operation(tool, params)
            return True
        if self.read_restricted:
            # A generic mutation can return existing contents too. Only known
            # target schemas are allowed; existing sources must be readable.
            if tool not in _CREATE_PARENT_TOOLS | _COPY_TOOLS | _FILE_TARGET_TOOLS | {_MOVE_TOOL}:
                raise PolicyError(f"{tool} 未纳入受限读取白名单")
            if tool in _CREATE_PARENT_TOOLS:
                if locator(params) or params.get("file_ids") or params.get("parent_path") or params.get("dst_parent_id"):
                    raise PolicyError("新建操作的目标只能通过 parent_id 指定")
            elif tool == _MOVE_TOOL:
                if not isinstance(params.get("file_ids"), list) or not params["file_ids"] or locator(params):
                    raise PolicyError("移动操作必须提供 file_ids")
                for fid in params["file_ids"]:
                    await self.check_read_target({"file_id": str(fid)})
            else:
                read_loc = {key: str(params[key]) for key in ("file_id", "link_id", "url") if params.get(key)}
                if params.get("file_ids") or params.get("parent_path") or params.get("parent_id"):
                    raise PolicyError("操作必须提供单一文件标识")
                await self.check_read_target(read_loc)
        loc = locator(params)
        if sum(bool(params.get(key)) for key in ("file_id", "link_id", "url")) > 1:
            raise PolicyError("file_id / link_id / url 必须三选一，不能混用目标标识")
        file_ids = params.get("file_ids")
        if file_ids is not None:
            if not isinstance(file_ids, list) or not file_ids or any(
                not isinstance(fid, str) or not fid.strip() for fid in file_ids
            ):
                raise PolicyError("file_ids 必须是非空文件 ID 列表")
            for fid in file_ids:
                await self.check_target({"file_id": fid})
        if not self.restricted:
            if loc:
                await self.check_target(loc)
            if params.get("parent_id"):
                await self.check_parent(str(params["parent_id"]))
            if params.get("dst_parent_id"):
                await self.check_parent(str(params["dst_parent_id"]))
            return False

        # In a selected-folder policy, validate the parameter that the
        # documented operation actually uses.  Extra locator-looking fields
        # are rejected so they cannot authorize a different target.
        if tool in _CREATE_PARENT_TOOLS:
            if loc or file_ids is not None or params.get("dst_parent_id") or params.get("parent_path"):
                raise PolicyError(f"{tool} 的目标只能通过 parent_id 指定")
            await self.check_parent(str(params["parent_id"]) if params.get("parent_id") else None)
            return False
        if tool == _MOVE_TOOL:
            if loc or params.get("parent_id") or file_ids is None or not params.get("dst_parent_id"):
                raise PolicyError("drive.move_file 必须同时提供 file_ids 和 dst_parent_id")
            await self.check_parent(str(params["dst_parent_id"]))
            return False
        if tool in _COPY_TOOLS:
            if not loc or file_ids is not None or not params.get("dst_parent_id"):
                raise PolicyError(f"{tool} 必须同时提供源文件标识和 dst_parent_id")
            await self.check_read_target(loc)
            await self.check_parent(str(params["dst_parent_id"]))
            return False
        if tool not in _FILE_TARGET_TOOLS:
            raise PolicyError(f"{tool} 的写入目标参数未纳入受限通用调用白名单")
        if not loc or file_ids is not None or params.get("parent_id") or params.get("dst_parent_id"):
            raise PolicyError(f"{tool} 必须提供单一文件标识")
        await self.check_target(loc)
        return False
