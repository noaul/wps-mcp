"""Read-result filtering and opaque, caller-bound continuation tokens."""

from __future__ import annotations

import json
import secrets
import time
from collections import OrderedDict
from typing import Any, Awaitable, Callable

from .policy import DISCOVERY_TOOLS, Policy, PolicyError


class ScopedReads:
    def __init__(self):
        self._continuations: OrderedDict[str, tuple[float, str, str]] = OrderedDict()

    def _issue(self, binding: str, upstream: str) -> str:
        token = secrets.token_urlsafe(32)
        self._continuations[token] = (time.monotonic(), binding, upstream)
        while len(self._continuations) > 4096:
            self._continuations.popitem(last=False)
        return token

    def _resolve(self, token: str, binding: str) -> str:
        record = self._continuations.get(token) if isinstance(token, str) else None
        if record is None or record[1] != binding or time.monotonic() - record[0] > 900:
            raise PolicyError("分页或读取任务凭据无效、已过期或不属于当前读取范围，请重新发起读取")
        return record[2]

    async def call(
        self, policy: Policy, caller: str, tool: str, params: dict[str, Any],
        invoke: Callable[[str, dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        fid = await policy.check_read_operation(tool, params)
        params = dict(params)
        if tool == "drive.list_my_files":
            # A virtual root lets a credential discover its configured nested
            # folders without disclosing their unreadable parents/siblings.
            if params.get("page_token"):
                raise PolicyError("受限根目录不支持分页，请进入可读目录浏览")
            items = []
            for fid in sorted(set().union(*policy.read_constraints)):
                if await policy.can_read({"file_id": fid}):
                    _, info = await policy.resolve_file_id({"file_id": fid})
                    items.append(info)
            return {"items": items}

        discovery = tool in DISCOVERY_TOOLS
        if not discovery:
            # Authorize the same canonical target that is sent upstream.
            for key in ("file_id", "link_id", "url"):
                params.pop(key, None)
            params["file_id"] = fid
        token_fields = {"page_token", "task_id"}
        if tool == "dbsheet.list_records":
            token_fields.add("offset")
        binding = json.dumps([
            caller, tool, [sorted(roots) for roots in policy.read_constraints],
            {k: v for k, v in params.items() if k not in token_fields},
        ], sort_keys=True, ensure_ascii=False)
        for field in token_fields:
            if params.get(field):
                params[field] = self._resolve(params[field], binding + ":" + field)
        data = await invoke(tool, params)
        if discovery:
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise PolicyError("无法安全解析受限目录列表")
            items = []
            for item in data["items"]:
                if not isinstance(item, dict):
                    continue
                info = item.get("file", item)
                if not isinstance(info, dict) or info.get("type") == "shortcut":
                    continue
                fid = info.get("id") or info.get("file_id")
                if not fid or not await policy.can_read({"file_id": str(fid)}):
                    continue
                # file_src.path can name ancestors outside the read boundary.
                items.append({k: v for k, v in item.items() if k != "file_src"})
            filtered: dict[str, Any] = {"items": items}
            if data.get("next_page_token"):
                filtered["next_page_token"] = self._issue(binding + ":page_token", str(data["next_page_token"]))
            return filtered
        if isinstance(data, dict) and (data.get("task_id") or data.get("next_page_token")):
            data = dict(data)
            if data.get("task_id"):
                data["task_id"] = self._issue(binding + ":task_id", str(data["task_id"]))
            if data.get("next_page_token"):
                data["next_page_token"] = self._issue(binding + ":page_token", str(data["next_page_token"]))
        if tool == "dbsheet.list_records" and isinstance(data, dict) and isinstance(data.get("detail"), dict):
            data = {**data, "detail": dict(data["detail"])}
            if data["detail"].get("offset"):
                data["detail"]["offset"] = self._issue(binding + ":offset", str(data["detail"]["offset"]))
        return data
