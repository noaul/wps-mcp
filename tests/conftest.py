import json
import os
import stat
import sys
from pathlib import Path

import pytest

from wps_mcp.auth import hash_key
from wps_mcp.config import Settings
from wps_mcp.idp import hash_password

HERE = Path(__file__).parent
PASSWORD = "correct horse battery"
API_KEY = "wpsk_test_key_123"


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    """A kdocs-cli stand-in plus a helper to inspect/seed its state."""
    script = tmp_path / "kdocs-cli"
    script.write_text(f"#!{sys.executable}\n" + (HERE / "fake_kdocs_cli.py").read_text())
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"files": {}}))
    monkeypatch.setenv("FAKE_KDOCS_STATE", str(state))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    class Fake:
        path = str(script)

        @staticmethod
        def seed(files: dict):
            data = json.loads(state.read_text())
            data["files"].update(files)
            state.write_text(json.dumps(data, ensure_ascii=False))

        store = home / ".config" / "kdocs-cli" / "token.enc"

        @staticmethod
        def state() -> dict:
            return json.loads(state.read_text())

    return Fake()


@pytest.fixture
def make_settings(tmp_path, fake_cli):
    pw_hash = hash_password(PASSWORD)

    def factory(**overrides) -> Settings:
        values = dict(
            public_base_url="http://127.0.0.1:8787",
            jwt_signing_key="s" * 48,
            admin_password_hash=pw_hash,
            static_keys=f"test:{hash_key(API_KEY)}",
            kdocs_token="good-token",
            kdocs_cli=fake_cli.path,
            data_dir=tmp_path / "data",
            kdocs_refs_dir=HERE / "refs",
        )
        values.update(overrides)
        return Settings(**values)

    return factory


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith("WPS_MCP_"):
            monkeypatch.delenv(key)
