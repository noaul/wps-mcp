"""Async wrapper around the official ``kdocs-cli`` binary.

Parameters are always written to a private temp file and passed with
``--file`` so that large or non-ASCII payloads never touch argv or a shell.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Error codes documented in the kdocs skill (SKILL.md "错误速查").
_TOKEN_HINT = "kdocs token 已失效或未配置。请在 kdocs.cn 右上角菜单「金山文档Skill」重新获取 token，并更新网关的 WPS_MCP_KDOCS_TOKEN。"
_HINTS = {
    "400006": _TOKEN_HINT,
    "401": _TOKEN_HINT,
    "429001": "金山文档接口限频。请等待响应中的恢复时间后再试，期间不要重试。",
    "429002": "金山文档接口熔断中。熔断期内不要再发请求。",
    "403001": "该账号不是个人账号，kdocs-cli 仅支持个人 WPS 账号。",
    "403": "当前账号对目标文件无权限，请勿重试或绕过。",
}
_NO_RETRY = {"429001", "429002", "429", "403", "403001", "400006", "401"}
# kdocs-cli reports transport-level failures as plain text on stderr, e.g.
#   Error: HTTP 401: {"code":401,"message":"Unauthorized"}
_HTTP_ERR = re.compile(r"HTTP (\d{3}): (\{.*\})", re.S)

_TOOL_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
_TOOL_SERVICES = {"drive", "sheet", "otl", "dbsheet", "form", "wpp", "aippt", "wps", "pdf", "kwiki"}


class KdocsError(Exception):
    def __init__(self, code: str, message: str, data: Any = None):
        self.code = code
        self.message = message
        self.data = data
        hint = _HINTS.get(code)
        super().__init__(f"[{code}] {message}" + (f" — {hint}" if hint else ""))

    @property
    def retryable(self) -> bool:
        return self.code not in _NO_RETRY


@dataclass
class KdocsResult:
    code: str
    message: str
    data: Any
    raw: dict[str, Any]


def build_command(tool: str) -> list[str]:
    """Translate a reference tool name into kdocs-cli argv.

    kdocs-cli accepts action names exactly as written in the reference docs
    (underscores intact), and validates them locally — unlike ``call``:

    - ``read_file`` / ``drive.read_file`` -> ``drive read_file``
    - ``sheet.get_range_data``            -> ``sheet get_range_data``
    - ``wpp.shape.texts.find_replace``    -> ``wpp shape.texts.find_replace``
    """
    if not _TOOL_RE.match(tool):
        raise ValueError(f"invalid kdocs tool name: {tool!r}")
    service, _, action = qualify(tool).partition(".")
    if service not in _TOOL_SERVICES:
        raise ValueError(f"unsupported kdocs tool service: {service!r}")
    return [service, action]


def qualify(tool: str) -> str:
    """Return the canonical ``service.tool`` name (bare names belong to drive)."""
    return tool if "." in tool else f"drive.{tool}"


class KdocsClient:
    def __init__(
        self,
        token: str | None,
        cli: str = "kdocs-cli",
        timeout_ms: int = 60_000,
        max_concurrency: int = 4,
        token_file: Path | None = None,
    ):
        self._env_token = token
        self._token_file = token_file
        self._file_token: tuple[float, str] | None = None
        self._cli = cli
        self._timeout_ms = timeout_ms
        self._sem = asyncio.Semaphore(max_concurrency)
        self._file_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._tmpdir = tempfile.mkdtemp(prefix="wps-mcp-")
        os.chmod(self._tmpdir, 0o700)

    @property
    def _token(self) -> str | None:
        """Token from the data-dir file (set via `wps-mcp set-token`, hot-reloaded),
        falling back to the environment."""
        if self._token_file is not None:
            try:
                mtime = self._token_file.stat().st_mtime
            except FileNotFoundError:
                self._file_token = None
            else:
                if self._file_token is None or self._file_token[0] != mtime:
                    value = self._token_file.read_text(encoding="utf-8").strip()
                    self._file_token = (mtime, value)
                if self._file_token[1]:
                    return self._file_token[1]
        return self._env_token

    @property
    def token_source(self) -> str:
        """"file" (wps-mcp set-token), "env" (WPS_MCP_KDOCS_TOKEN), or "cli-store"
        (kdocs-cli's own store, filled by `kdocs-cli auth login` / the admin page)."""
        token = self._token
        if token and self._file_token and token == self._file_token[1]:
            return "file"
        return "env" if token else "cli-store"

    @property
    def configured(self) -> bool:
        return shutil.which(self._cli) is not None

    def subprocess_env(self) -> dict[str, str]:
        """The token travels in KINGSOFT_DOCS_TOKEN (documented kdocs-cli input),
        never in argv where any process could read it."""
        env = {k: v for k, v in os.environ.items() if k != "KINGSOFT_DOCS_TOKEN"}
        token = self._token
        if token:
            env["KINGSOFT_DOCS_TOKEN"] = token
        return env

    async def run_raw(self, *args: str, timeout: float = 30) -> tuple[int, str, str]:
        """Run a non-tool kdocs-cli command (auth status, version...)."""
        proc = await asyncio.create_subprocess_exec(
            self._cli, *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=self.subprocess_env(),
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return -1, "", "timeout"
        return proc.returncode or 0, self._redact(out.decode("utf-8", "replace")), self._redact(err.decode("utf-8", "replace"))

    def file_lock(self, key: str | None) -> asyncio.Lock:
        """Serialize writes to the same document."""
        return self._file_locks[key or "__global__"]

    async def call(
        self, tool: str, params: dict[str, Any] | None = None, timeout_ms: int | None = None
    ) -> KdocsResult:
        timeout_ms = timeout_ms or self._timeout_ms
        argv = [self._cli, *build_command(tool)]
        fd, path = tempfile.mkstemp(dir=self._tmpdir, suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(params or {}, fh, ensure_ascii=False)
            argv += ["--file", path, "--compact", "--timeout", str(timeout_ms)]
            async with self._sem:
                proc = await asyncio.create_subprocess_exec(
                    *argv,
                    env=self.subprocess_env(),
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, stderr = await asyncio.wait_for(
                        proc.communicate(), timeout=timeout_ms / 1000 + 15
                    )
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
                    raise KdocsError("timeout", f"kdocs-cli 超时（{timeout_ms} ms）：{tool}")
        finally:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        return self._parse(tool, proc.returncode, stdout, stderr)

    def _redact(self, text: str) -> str:
        for secret in {self._env_token, self._file_token[1] if self._file_token else None}:
            if secret:
                text = text.replace(secret, "***")
        return text

    def _parse(self, tool: str, rc: int | None, stdout: bytes, stderr: bytes) -> KdocsResult:
        out = self._redact(stdout.decode("utf-8", "replace")).strip()
        err = self._redact(stderr.decode("utf-8", "replace")).strip()
        try:
            payload = json.loads(out) if out else None
        except json.JSONDecodeError:
            payload = None
        if not isinstance(payload, dict):
            http = _HTTP_ERR.search(err or out)
            if http:
                try:
                    body = json.loads(http.group(2))
                except json.JSONDecodeError:
                    body = {}
                code = str(body.get("code") or http.group(1))
                raise KdocsError(code, str(body.get("message") or body.get("msg") or f"HTTP {http.group(1)}"), body.get("data"))
            logger.warning("kdocs-cli %s rc=%s non-JSON output: %s %s", tool, rc, out[:300], err[:300])
            text = (err or out or f"exit code {rc}")[:1000]
            if "unknown action" in text or "unknown service" in text:
                text += "（工具名不存在：请用 kdocs_reference 核对工具名，或升级 kdocs-cli）"
            raise KdocsError("cli_error", text)
        code = str(payload.get("code", "0" if rc == 0 else "cli_error"))
        message = str(payload.get("msg") or payload.get("message") or "")
        data = payload.get("data")
        if code != "0":
            raise KdocsError(code, message or err[:500], data)
        # Raw drive actions in CLI 2.7.1 preserve the upstream code/data/msg
        # response inside the CLI's own envelope. Workflow actions (such as
        # list_my_files) return data directly. Normalize at this boundary so
        # authorization always sees actual file metadata and business errors.
        for _ in range(4):
            if not (isinstance(data, dict) and "code" in data and "data" in data
                    and set(data) <= {"code", "data", "msg", "message"}):
                break
            code = str(data["code"])
            message = str(data.get("msg") or data.get("message") or message)
            data = data["data"]
            if code != "0":
                raise KdocsError(code, message, data)
        return KdocsResult(code=code, message=message, data=data, raw=payload)
