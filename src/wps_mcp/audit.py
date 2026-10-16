"""Append-only JSONL audit log. Never records document content or tokens."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

_SAFE_KEYS = {
    "file_id", "link_id", "parent_id", "dst_parent_id", "file_ids", "name", "dst_name",
    "file_extension", "worksheet_id", "slide_id", "paragraph_index", "scope", "verb",
    "mode", "format", "keyword", "tool", "key_id", "client_id", "ip", "changes", "enabled",
}


class AuditLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, *, caller: str, tool: str, params: dict[str, Any], ok: bool, error: str | None = None) -> None:
        entry = {
            "ts": round(time.time(), 3),
            "caller": caller,
            "tool": tool,
            "params": {k: v for k, v in params.items() if k in _SAFE_KEYS},
            "ok": ok,
        }
        if error:
            entry["error"] = error[:500]
        line = json.dumps(entry, ensure_ascii=False)
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
