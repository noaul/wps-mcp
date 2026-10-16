"""Runtime configuration.

Every setting reads from an environment variable prefixed with ``WPS_MCP_``
(e.g. ``WPS_MCP_PUBLIC_BASE_URL``). Secrets may instead be provided as files
in ``/run/secrets`` (Docker secrets), named after the lower-case field.
"""

from __future__ import annotations

import os
from functools import cached_property
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRETS_DIR = "/run/secrets"


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WPS_MCP_",
        env_file=".env",
        extra="ignore",
        secrets_dir=_SECRETS_DIR if os.path.isdir(_SECRETS_DIR) else None,
    )

    # --- network -----------------------------------------------------------
    public_base_url: str = Field(
        description="Public HTTPS origin clients use, e.g. https://wps.example.com"
    )
    internal_base_url: str | None = Field(
        default=None,
        description="URL the gateway uses to reach its own IdP token endpoint. "
        "Defaults to http://127.0.0.1:<port>.",
    )
    host: str = "0.0.0.0"
    port: int = 8787
    mcp_path: str = "/mcp"
    sse_path: str = "/sse"
    enable_sse: bool = True

    # --- kdocs backend -----------------------------------------------------
    kdocs_token: SecretStr | None = None
    kdocs_cli: str = "kdocs-cli"
    kdocs_timeout_ms: int = 60_000
    kdocs_refs_dir: Path | None = Field(
        default=None,
        description="Directory holding the kdocs-skill SKILL.md and references/",
    )

    # --- auth ----------------------------------------------------------------
    admin_password_hash: SecretStr | None = Field(
        default=None, description="argon2 hash, see `wps-mcp hash-password`"
    )
    admin_password: SecretStr | None = Field(
        default=None, description="Plain password alternative; hashed in memory at startup"
    )
    jwt_signing_key: SecretStr = Field(
        description="High-entropy secret (>=32 chars) for signing gateway tokens"
    )
    static_keys: str = Field(
        default="",
        description="Comma list of name:sha256hex API keys for Bearer clients",
    )
    enable_oauth: bool = True
    enable_url_key: bool = Field(
        default=False,
        description="Accept /k/<api-key>/mcp for clients that cannot send headers",
    )
    allowed_client_redirect_uris: str = Field(
        default="",
        description="Optional comma list of redirect URI patterns for OAuth clients. "
        "Empty means any registered redirect URI with a safe scheme.",
    )
    oauth_consent: str = Field(default="remember", pattern="^(always|remember)$")
    login_max_failures: int = 5
    login_lockout_seconds: int = 900

    # --- safety policy -------------------------------------------------------
    read_root_folder_ids: str = Field(
        default="",
        description="Comma list of readable folder ids (recursive); empty means unrestricted.",
    )
    write_root_folder_ids: str = Field(
        default="",
        description="Comma list of folder ids; when set, writes are only allowed "
        "inside these folders (recursively).",
    )
    allow_destructive: bool = False
    allow_public_share: bool = False
    enable_generic_call: bool = True
    max_read_chars: int = 60_000
    max_upload_bytes: int = 10 * 1024 * 1024

    # --- storage -------------------------------------------------------------
    data_dir: Path = Path("./data")

    @field_validator("kdocs_token", "admin_password", "admin_password_hash", "internal_base_url",
                     "kdocs_refs_dir", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("public_base_url")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @field_validator("jwt_signing_key")
    @classmethod
    def _key_length(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("jwt_signing_key must be at least 32 characters")
        return v

    @cached_property
    def internal_url(self) -> str:
        return (self.internal_base_url or f"http://127.0.0.1:{self.port}").rstrip("/")

    @cached_property
    def static_key_hashes(self) -> dict[str, str]:
        """Map sha256 hex digest -> key name."""
        out: dict[str, str] = {}
        for entry in _csv(self.static_keys):
            name, _, digest = entry.rpartition(":")
            digest = digest.lower()
            if len(digest) != 64:
                raise ValueError(f"static key entry {entry!r} is not name:sha256hex")
            out[digest] = name or "key"
        return out

    @cached_property
    def read_roots(self) -> list[str]:
        return _csv(self.read_root_folder_ids)

    @cached_property
    def write_roots(self) -> list[str]:
        return _csv(self.write_root_folder_ids)

    @cached_property
    def redirect_patterns(self) -> list[str] | None:
        patterns = _csv(self.allowed_client_redirect_uris)
        return patterns or None

    @cached_property
    def refs_dir(self) -> Path | None:
        if self.kdocs_refs_dir:
            return self.kdocs_refs_dir
        bundled = Path(__file__).parent / "kdocs_refs"
        return bundled if (bundled / "SKILL.md").exists() else None
