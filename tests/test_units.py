import pytest

from wps_mcp import sheetutil
from wps_mcp.kdocs import KdocsClient, KdocsError, build_command
from wps_mcp.policy import Policy, PolicyError, is_destructive, is_public_share, is_read_only


def test_build_command():
    assert build_command("read_file") == ["drive", "read_file"]
    assert build_command("drive.read_file") == ["drive", "read_file"]
    assert build_command("sheet.get_range_data") == ["sheet", "get_range_data"]
    assert build_command("wps.texts.font_batch") == ["wps", "texts.font_batch"]
    assert build_command("wpp.shape.texts.find_replace") == ["wpp", "shape.texts.find_replace"]
    for bad in ["../x", "drive read", "a;b", "", "Drive.x"]:
        with pytest.raises(ValueError):
            build_command(bad)


@pytest.mark.parametrize("tool,params,expected", [
    ("otl.block_delete", {}, True),
    ("sheet.delete_range_data", {}, True),
    ("drive.cancel_share", {}, True),
    ("kwiki.close_knowledge_view", {}, True),
    ("wps.texts.content", {"verb": "delete"}, True),
    ("drive.create_empty_file", {"on_name_conflict": "overwrite"}, True),
    ("otl.insert_content", {"mode": "replace"}, True),
    ("drive.upload_replace_file", {}, True),
    ("wps.texts.content", {"verb": "update"}, False),
    ("sheet.update_range_data", {}, False),
    ("drive.create_file_with_content", {"on_name_conflict": "rename"}, False),
])
def test_destructive(tool, params, expected):
    assert is_destructive(tool, params) is expected


@pytest.mark.parametrize("tool,params,expected", [
    ("drive.read_file", {}, True),
    ("search_files", {}, True),
    ("sheet.get_range_data", {}, True),
    ("wps.texts.content", {"verb": "query"}, True),
    ("wps.texts.content", {"verb": "update"}, False),
    ("wps.texts.count", {}, True),
    ("wpp.slide.items.list", {}, True),
    ("sheet.update_range_data", {}, False),
    ("drive.move_file", {}, False),
])
def test_read_only(tool, params, expected):
    assert is_read_only(tool, params) is expected


def test_public_share():
    assert is_public_share("drive.share_file", {"scope": "anyone"})
    assert not is_public_share("drive.share_file", {"scope": "users"})


def test_sheetutil_roundtrip():
    assert sheetutil.parse_cell("A1") == (0, 0)
    assert sheetutil.parse_cell("AA10") == (9, 26)
    assert sheetutil.parse_range("C3:A1") == {"rowFrom": 0, "rowTo": 2, "colFrom": 0, "colTo": 2}
    assert sheetutil.index_to_col(27) == "AB"
    items = sheetutil.values_to_range_data(1, 2, [["a", None, 3], [True]])
    assert [(i["rowFrom"], i["colFrom"], i["formula"]) for i in items] == [(1, 2, "a"), (1, 4, "3"), (2, 2, "TRUE")]
    with pytest.raises(ValueError):
        sheetutil.parse_cell("1A")


async def test_client_calls_and_redacts(fake_cli):
    client = KdocsClient("good-token", cli=fake_cli.path)
    fake_cli.seed({"x": {"id": "x", "name": "周报.otl", "parent_id": "0"}})
    res = await client.call("drive.get_file_info", {"file_id": "x"})
    assert res.data["name"] == "周报.otl"
    call = fake_cli.state()["calls"][-1]
    assert call == {"tool": "drive.get_file_info", "params": {"file_id": "x"}, "env_token": True}

    bad = KdocsClient("wrong-token", cli=fake_cli.path)
    with pytest.raises(KdocsError) as exc:
        await bad.call("drive.get_file_info", {"file_id": "x"})
    assert exc.value.code == "400006"
    assert "wrong-token" not in str(exc.value)
    assert not exc.value.retryable

    revoked = KdocsClient("revoked-token", cli=fake_cli.path)
    with pytest.raises(KdocsError) as exc:
        await revoked.call("drive.list_latest_items", {})
    assert exc.value.code == "401" and "重新获取 token" in str(exc.value)


async def test_policy_write_roots(fake_cli):
    fake_cli.seed({
        "root": {"id": "root", "name": "AI", "parent_id": "0"},
        "sub": {"id": "sub", "name": "sub", "parent_id": "root"},
        "doc": {"id": "doc", "name": "a.otl", "parent_id": "sub"},
        "other": {"id": "other", "name": "b.otl", "parent_id": "0"},
    })
    policy = Policy(KdocsClient("good-token", cli=fake_cli.path), ["root"], False, False)
    assert await policy.check_target({"file_id": "doc"}) == "doc"
    with pytest.raises(PolicyError):
        await policy.check_target({"file_id": "other"})
    await policy.check_parent("sub")
    with pytest.raises(PolicyError):
        await policy.check_parent(None)
    with pytest.raises(PolicyError):
        await policy.check_generic("otl.block_delete", {"file_id": "doc"})
    with pytest.raises(PolicyError):
        await policy.check_generic("drive.share_file", {"file_id": "doc", "scope": "anyone"})
    assert await policy.check_generic("drive.read_file", {"file_id": "other"}) is True
    assert await policy.check_generic("wps.texts.font", {"file_id": "doc"}) is False
    with pytest.raises(PolicyError):
        await policy.check_generic("wps.texts.font", {"file_id": "other"})


def test_plain_admin_password(make_settings):
    from wps_mcp.auth import build_auth

    settings = make_settings(admin_password_hash=None, admin_password="a-long-password")
    _, idp, _ = build_auth(settings)
    assert idp is not None and idp._check_password("a-long-password") and not idp._check_password("nope")


async def test_token_file_hot_reload(fake_cli, tmp_path):
    token_file = tmp_path / "kdocs_token"
    client = KdocsClient("stale", cli=fake_cli.path, token_file=token_file)
    fake_cli.seed({"x": {"id": "x", "name": "a.otl", "parent_id": "0"}})
    with pytest.raises(KdocsError):
        await client.call("drive.get_file_info", {"file_id": "x"})
    assert client.token_source == "env"
    token_file.write_text("good-token\n")
    res = await client.call("drive.get_file_info", {"file_id": "x"})
    assert res.data["id"] == "x" and client.token_source == "file"


def test_blank_env_values_are_unset(make_settings):
    s = make_settings(kdocs_token="", admin_password="  ")
    assert s.kdocs_token is None and s.admin_password is None
