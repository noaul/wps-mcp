"""Per-credential access control: managed API keys, OAuth clients and their
capability / folder policies, persisted in ``data/access.json``."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from fastmcp.server.auth import AccessToken, TokenVerifier

KEY_PREFIX = "wpsk_"
MAX_KEYS = 100
_TOUCH_INTERVAL = 60

# capability id -> (label, description, tools)
CAPABILITIES: dict[str, tuple[str, str, list[str]]] = {
    "files.read": ("读取", "搜索、浏览目录、读取正文/表格/幻灯片、获取链接", [
        "search_files", "list_folder", "list_recent", "get_file_info", "get_file_link",
        "get_download_link", "read_document", "word_get_paragraphs", "sheet_info",
        "sheet_read_range", "slides_list",
    ]),
    "files.create": ("新建", "新建文档/文件夹、上传、复制", [
        "create_document", "create_folder", "upload_file", "copy_file",
    ]),
    "files.edit": ("编辑", "修改智能文档、Word 段落与替换、表格写入、幻灯片替换", [
        "smart_doc_insert", "word_replace_text", "word_set_paragraph", "word_insert_text",
        "sheet_write_range", "sheet_append_rows", "slide_replace_text",
    ]),
    "files.organize": ("整理", "移动、重命名", ["move_files", "rename_file"]),
    "files.overwrite": ("整份覆盖", "用新内容全量覆盖文件（自动备份）", ["replace_file_content"]),
    "files.share": ("分享", "开启分享链接", ["share_file"]),
    "advanced.call": ("高级调用", "kdocs_call：调用任意 kdocs 原子能力（仍受删除/公开分享禁令约束）", ["kdocs_call"]),
}
ALWAYS_ALLOWED = {"gateway_status", "kdocs_reference"}
TOOL_CAPABILITY = {tool: cap for cap, (_, _, tools) in CAPABILITIES.items() for tool in tools}

FULL_ACCESS = {"mode": "full", "capabilities": [], "write_scope": "all", "write_folders": [], "read_scope": "all", "read_folders": []}
READ_ONLY = {"mode": "capabilities", "capabilities": ["files.read"], "write_scope": "all", "write_folders": [], "read_scope": "all", "read_folders": []}


class AccessError(ValueError):
    pass


def normalize_access(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise AccessError("access 必须是对象")
    mode = raw.get("mode", "full")
    if mode not in ("full", "capabilities"):
        raise AccessError("mode 只能是 full 或 capabilities")
    caps = [c for c in raw.get("capabilities") or [] if isinstance(c, str)]
    unknown = set(caps) - set(CAPABILITIES)
    if unknown:
        raise AccessError(f"未知能力：{sorted(unknown)}")
    if mode == "capabilities" and not caps:
        raise AccessError("按能力授权时至少选择一项能力")
    result = {
        "mode": mode,
        "capabilities": sorted(set(caps)) if mode == "capabilities" else [],
    }
    for direction, label in (("read", "读取"), ("write", "写入")):
        scope = raw.get(f"{direction}_scope", "all")
        if scope not in ("all", "selected"):
            raise AccessError(f"{direction}_scope 只能是 all 或 selected")
        items = raw.get(f"{direction}_folders") or []
        if not isinstance(items, list):
            raise AccessError("文件夹必须是列表")
        folders = []
        for item in items:
            if isinstance(item, str):
                item = {"id": item}
            if not isinstance(item, dict):
                raise AccessError("文件夹 id 无效")
            fid = str(item.get("id") or "").strip()
            if not fid or fid == "0":
                raise AccessError("文件夹 id 无效")
            if not any(f["id"] == fid for f in folders):
                folders.append({"id": fid, "name": str(item.get("name") or "")[:120]})
        if scope == "selected" and not folders:
            raise AccessError(f"限定{label}目录时至少选择一个文件夹")
        result[f"{direction}_scope"] = scope
        result[f"{direction}_folders"] = folders if scope == "selected" else []
    return result


def tool_allowed(access: dict, tool: str) -> bool:
    if tool in ALWAYS_ALLOWED or access.get("mode") == "full":
        return True
    cap = TOOL_CAPABILITY.get(tool)
    return cap is not None and cap in access.get("capabilities", [])


def _now() -> int:
    return int(time.time())


class AccessStore:
    """JSON-file backed store; re-read when the file changes, written atomically."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self._mtime: float | None = None
        self._data: dict = {}
        self._touched: dict[str, float] = {}
        self._load()

    # -- persistence ------------------------------------------------------------
    def _empty(self) -> dict:
        return {"version": 1, "keys": [], "oauth_clients": {},
                "revoked_oauth_clients": {},
                "defaults": {"oauth_access": dict(FULL_ACCESS), "oauth_enabled": True},
                "updated_at": _now()}

    def _load(self) -> None:
        with self._lock:
            try:
                mtime = self.path.stat().st_mtime
            except FileNotFoundError:
                if self._mtime is None and not self._data:
                    self._data = self._empty()
                return
            if mtime == self._mtime:
                return
            data = json.loads(self.path.read_text(encoding="utf-8"))
            base = self._empty()
            base.update(data)
            # Older access files do not have revocation tombstones.
            base.setdefault("revoked_oauth_clients", {})
            for record in [*base["keys"], *base["oauth_clients"].values()]:
                record["access"] = normalize_access(record["access"])
            base["defaults"]["oauth_access"] = normalize_access(base["defaults"]["oauth_access"])
            self._data, self._mtime = base, mtime

    def _save(self) -> None:
        self._data["updated_at"] = _now()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
        self._mtime = self.path.stat().st_mtime

    def snapshot(self) -> dict:
        with self._lock:
            self._load()
            return json.loads(json.dumps(self._data))

    # -- API keys -----------------------------------------------------------------
    def _key(self, key_id: str) -> dict:
        for item in self._data["keys"]:
            if item["id"] == key_id:
                return item
        raise AccessError("API Key 不存在")

    def create_key(self, name: str, access: dict) -> tuple[dict, str]:
        name = name.strip()[:60]
        if not name:
            raise AccessError("名称不能为空")
        access = normalize_access(access)
        with self._lock:
            self._load()
            if len(self._data["keys"]) >= MAX_KEYS:
                raise AccessError(f"最多 {MAX_KEYS} 个 API Key")
            token = KEY_PREFIX + secrets.token_urlsafe(32)
            record = {"id": secrets.token_hex(6), "name": name, "sha256": _digest(token), "enabled": True,
                      "created_at": _now(), "rotated_at": None, "last_used_at": None, "access": access}
            self._data["keys"].append(record)
            self._save()
            return _public_key(record), token

    def update_key(self, key_id: str, *, name: str | None = None, enabled: bool | None = None,
                   access: dict | None = None) -> dict:
        with self._lock:
            self._load()
            record = self._key(key_id)
            if name is not None:
                if not name.strip():
                    raise AccessError("名称不能为空")
                record["name"] = name.strip()[:60]
            if enabled is not None:
                record["enabled"] = bool(enabled)
            if access is not None:
                record["access"] = normalize_access(access)
            self._save()
            return _public_key(record)

    def rotate_key(self, key_id: str) -> tuple[dict, str]:
        with self._lock:
            self._load()
            record = self._key(key_id)
            token = KEY_PREFIX + secrets.token_urlsafe(32)
            record["sha256"] = _digest(token)
            record["rotated_at"] = _now()
            self._save()
            return _public_key(record), token

    def delete_key(self, key_id: str) -> None:
        with self._lock:
            self._load()
            record = self._key(key_id)
            self._data["keys"].remove(record)
            self._save()

    def match_key(self, token: str) -> dict | None:
        if not token.startswith(KEY_PREFIX):
            return None
        digest = _digest(token)
        with self._lock:
            self._load()
            found = None
            for item in self._data["keys"]:
                if hmac.compare_digest(item["sha256"], digest):
                    found = item
            return found if found and found.get("enabled") else None

    # -- OAuth clients --------------------------------------------------------------
    def oauth_revoked(self, client_id: str) -> bool:
        with self._lock:
            self._load()
            return client_id in self._data.get("revoked_oauth_clients", {})

    def oauth_client(self, client_id: str, name: str | None = None, provider: str | None = None) -> dict:
        """Return the policy record for an OAuth client, registering it on first sight
        (dynamically registered clients get the default policy)."""
        with self._lock:
            self._load()
            clients = self._data["oauth_clients"]
            if client_id in self._data.get("revoked_oauth_clients", {}):
                return {
                    "name": client_id, "enabled": False, "provider": provider or "other",
                    "managed": False, "first_seen": None, "last_used_at": None,
                    "access": dict(READ_ONLY), "revoked": True,
                }
            record = clients.get(client_id)
            if record is None:
                defaults = self._data["defaults"]
                record = {"name": (name or client_id)[:120], "enabled": bool(defaults.get("oauth_enabled", True)),
                          "provider": provider or "other", "managed": False,
                          "first_seen": _now(), "last_used_at": _now(),
                          "access": normalize_access(defaults.get("oauth_access") or FULL_ACCESS)}
                clients[client_id] = record
                self._save()
            else:
                changed = False
                if name and record.get("name") == client_id:
                    record["name"] = name[:120]
                    changed = True
                if provider and (not record.get("provider") or (
                    record.get("provider") == "other" and provider != "other" and not record.get("managed")
                )):
                    record["provider"] = provider
                    changed = True
                if record.get("first_seen") is None:
                    record["first_seen"] = _now()
                    changed = True
                if changed:
                    self._save()
            return dict(record)

    def create_managed_oauth(self, client_id: str, *, provider: str, name: str,
                             redirect_uris: list[str], access: dict | None = None) -> dict:
        """Pre-created confidential client (Client ID + Secret entered in the client app)."""
        name = name.strip()[:60]
        if not name:
            raise AccessError("名称不能为空")
        with self._lock:
            self._load()
            if client_id in self._data.get("revoked_oauth_clients", {}):
                raise AccessError("Client ID 已被撤销，不能复用")
            if client_id in self._data["oauth_clients"]:
                raise AccessError("Client ID 已存在")
            record = {"name": name, "enabled": True, "provider": provider, "managed": True,
                      "redirect_uris": redirect_uris, "created_at": _now(), "rotated_at": None,
                      "first_seen": None, "last_used_at": None,
                      "access": normalize_access(access or READ_ONLY)}
            self._data["oauth_clients"][client_id] = record
            self._save()
            return dict(record, client_id=client_id)

    def oauth_record(self, client_id: str) -> dict:
        with self._lock:
            self._load()
            record = self._data["oauth_clients"].get(client_id)
            if record is None:
                raise AccessError("OAuth 客户端不存在")
            return dict(record, client_id=client_id)

    def update_oauth(self, client_id: str, *, name: str | None = None, enabled: bool | None = None,
                     access: dict | None = None, redirect_uris: list[str] | None = None,
                     rotated: bool = False) -> dict:
        with self._lock:
            self._load()
            record = self._data["oauth_clients"].get(client_id)
            if record is None:
                raise AccessError("OAuth 客户端不存在")
            if name is not None and name.strip():
                record["name"] = name.strip()[:120]
            if enabled is not None:
                record["enabled"] = bool(enabled)
            if access is not None:
                record["access"] = normalize_access(access)
            if redirect_uris is not None:
                record["redirect_uris"] = redirect_uris
            if rotated:
                record["rotated_at"] = _now()
            self._save()
            return dict(record, client_id=client_id)

    def delete_oauth(self, client_id: str) -> dict:
        with self._lock:
            self._load()
            record = self._data["oauth_clients"].pop(client_id, None)
            if record is None:
                raise AccessError("OAuth 客户端不存在")
            self._data.setdefault("revoked_oauth_clients", {})[client_id] = _now()
            self._save()
            return record

    def set_defaults(self, *, oauth_access: dict | None = None, oauth_enabled: bool | None = None) -> dict:
        with self._lock:
            self._load()
            if oauth_access is not None:
                self._data["defaults"]["oauth_access"] = normalize_access(oauth_access)
            if oauth_enabled is not None:
                self._data["defaults"]["oauth_enabled"] = bool(oauth_enabled)
            self._save()
            return dict(self._data["defaults"])

    # -- usage ------------------------------------------------------------------------
    def touch(self, kind: str, ident: str) -> None:
        """Record last use, writing at most once per minute per credential."""
        key = f"{kind}:{ident}"
        now = time.time()
        if now - self._touched.get(key, 0) < _TOUCH_INTERVAL:
            return
        self._touched[key] = now
        with self._lock:
            self._load()
            if kind == "apikey":
                for item in self._data["keys"]:
                    if item["id"] == ident:
                        item["last_used_at"] = int(now)
            elif kind == "oauth" and ident in self._data["oauth_clients"]:
                self._data["oauth_clients"][ident]["last_used_at"] = int(now)
            else:
                return
            self._save()


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _public_key(record: dict) -> dict:
    return {k: v for k, v in record.items() if k != "sha256"}


class ManagedKeyVerifier(TokenVerifier):
    """Bearer verifier for API keys created in the admin console."""

    def __init__(self, store: AccessStore, required_scopes: list[str] | None = None):
        super().__init__(required_scopes=required_scopes)
        self.store = store

    async def verify_token(self, token: str) -> AccessToken | None:
        record = self.store.match_key(token)
        if record is None:
            return None
        return AccessToken(token=token, client_id=f"apikey:{record['id']}",
                           scopes=list(self.required_scopes), subject="owner")
