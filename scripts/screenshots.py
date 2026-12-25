"""Capture Mail Hub MCP / DaMail-aligned WPS MCP console screenshots using synthetic responses."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent.parent
output = root / "docs" / "screenshots"
output.mkdir(parents=True, exist_ok=True)
base = "https://wps.ausrl.com/admin"

api = {
    "session": {"csrf": "demo", "expires_at": 1766678400},
    "overview": {
        "version": "0.2.0",
        "mcp_url": "https://wps.ausrl.com/mcp",
        "sse_url": "https://wps.ausrl.com/sse",
        "oauth_enabled": True,
        "token_source": "cli-store",
        "env_token_set": False,
        "kdocs": {"ok": True, "error": None, "checked_at": 1766649600},
        "wps_login": None,
        "password": {"source": "env", "changed_at": None, "min_length": 10},
        "global_policy": {
            "read_root_folder_ids": [],
            "write_root_folder_ids": ["1002"],
            "allow_destructive": False,
            "allow_public_share": False,
            "generic_call": True,
        },
        "capabilities": [
            {"id": "files.read", "label": "读取", "description": "搜索、列目录、读取正文", "tools": ["search_files", "read_document"]},
            {"id": "files.create", "label": "新建", "description": "新建文档与文件夹", "tools": ["create_document", "create_folder"]},
            {"id": "files.edit", "label": "编辑", "description": "修改段落、单元格与幻灯片", "tools": ["word_replace_text", "sheet_write_range"]},
            {"id": "files.organize", "label": "整理", "description": "移动、重命名与复制", "tools": ["move_files", "rename_file"]},
        ],
        "always_allowed": ["gateway_status", "kdocs_reference"],
        "oauth": {
            "issuer": "https://wps.ausrl.com/",
            "authorize": "https://wps.ausrl.com/authorize",
            "token": "https://wps.ausrl.com/token",
            "register": "https://wps.ausrl.com/register",
            "scope": "wps",
            "default_redirects": {
                "chatgpt": ["https://chatgpt.com/connector_platform_oauth_redirect"],
                "claude": ["https://claude.ai/api/mcp/auth_callback"],
                "gemini": [],
            },
        },
    },
    "credentials": {
        "keys": [
            {
                "id": "k_xiaomi01",
                "name": "小米手机",
                "enabled": True,
                "created_at": 1766630000,
                "last_used_at": 1766649200,
                "access": {
                    "mode": "capabilities",
                    "capabilities": ["files.read"],
                    "read_scope": "all",
                    "read_folders": [],
                    "write_scope": "selected",
                    "write_folders": [{"id": "1002", "name": "AI 工作区"}],
                },
            }
        ],
        "oauth": [
            {
                "client_id": "dcr_chatgpt_8f31a2",
                "name": "ChatGPT (chatgpt.com)",
                "provider": "chatgpt",
                "managed": False,
                "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
                "enabled": True,
                "first_seen": 1766635000,
                "last_used_at": 1766649500,
                "access": {
                    "mode": "capabilities",
                    "capabilities": ["files.read", "files.create", "files.edit"],
                    "read_scope": "all",
                    "read_folders": [],
                    "write_scope": "selected",
                    "write_folders": [{"id": "1002", "name": "AI 工作区"}],
                },
            },
            {
                "client_id": "gemini-wps-4c9e10",
                "name": "Gemini Web",
                "provider": "gemini",
                "managed": True,
                "redirect_uris": ["https://gemini.google.com/oauth/callback"],
                "enabled": True,
                "created_at": 1766638000,
                "last_used_at": 1766648900,
                "access": {
                    "mode": "capabilities",
                    "capabilities": ["files.read"],
                    "read_scope": "selected",
                    "read_folders": [{"id": "1001", "name": "科研论文资料"}],
                    "write_scope": "selected",
                    "write_folders": [{"id": "1002", "name": "AI 工作区"}],
                },
            },
        ],
        "defaults": {
            "oauth_enabled": True,
            "oauth_access": {
                "mode": "capabilities",
                "capabilities": ["files.read"],
                "read_scope": "all",
                "read_folders": [],
                "write_scope": "all",
                "write_folders": [],
            },
        },
        "env_keys": [],
    },
    "audit": {
        "entries": [
            {"ts": 1766649510, "caller": "dcr_chatgpt_8f31a2", "tool": "mcp.read_document", "params": {"file": "实验周报.otl"}, "ok": True},
            {"ts": 1766649200, "caller": "key:小米手机", "tool": "mcp.search_files", "params": {"query": "高温氧化"}, "ok": True},
            {"ts": 1766638010, "caller": "admin", "tool": "admin.oauth.create", "params": {"name": "Gemini Web"}, "ok": True},
        ]
    },
}


def intercept(route):
    url = route.request.url.split("?")[0]
    path = url.removeprefix(base).lstrip("/")
    if not url.startswith(base):
        route.abort()
    elif path.startswith("api/") and path[4:] in api:
        route.fulfill(json=api[path[4:]])
    elif path in ("", "assets/app.js", "assets/app.css"):
        route.fulfill(path=root / "src/wps_mcp/console" / (path[7:] or "index.html"))
    else:
        route.abort()


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("MCP_TEST_BROWSER") or None)
    for theme in ["light", "dark"]:
        page = browser.new_page(color_scheme=theme, viewport={"width": 1366, "height": 860})
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", intercept)
        page.goto(base)
        page.locator(".kpi-grid").first.wait_for()
        page.evaluate(
            f"localStorage.setItem('wps-mcp-theme', '{theme}'); document.documentElement.setAttribute('data-theme', '{theme}');"
        )
        assert "undefined" not in page.locator("body").inner_text()
        page.screenshot(path=output / f"console-{theme}.png", animations="disabled")

        page.locator(".nav-item").filter(has_text="客户端授权").click()
        page.locator(".client-list").first.wait_for()
        page.screenshot(path=output / f"clients-{theme}.png", animations="disabled")

        page.set_viewport_size({"width": 390, "height": 860})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        assert not errors, errors
        page.close()
    browser.close()
print("WPS MCP UI tests and screenshots passed.")
