"""Capture the local dashboard using only synthetic responses."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent.parent
output = root/"docs"/"screenshots"
output.mkdir(parents=True,exist_ok=True)
base = "https://mcp.example.org/admin"
api = {"session":{"csrf":"demo"},"overview":{"kdocs":{"ok":True},"token_source":"CLI",
       "mcp_url":"https://mcp.example.org/mcp","global_policy":{"read_root_folder_ids":["1001"],"write_root_folder_ids":["1002"]}},
       "credentials":{"keys":[],"oauth":[{"name":"工作空间","enabled":True,"provider":"chatgpt"}]},
       "audit":{"entries":[]}}
def intercept(route):
    url=route.request.url.split("?")[0]
    path=url.removeprefix(base).lstrip("/")
    if not url.startswith(base):route.abort()
    elif path.startswith('api/') and path[4:] in api:route.fulfill(json=api[path[4:]])
    elif path in ('','assets/app.js','assets/app.css'):route.fulfill(path=root/'src/wps_mcp/console'/(path[7:] or 'index.html'))
    else:route.abort()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("MCP_TEST_BROWSER"))
    for theme in ["light","dark"]:
        page=browser.new_page(color_scheme=theme,viewport={"width":1366,"height":860})
        page.set_default_timeout(4000)
        page.route("**/*",intercept)
        page.on('pageerror',lambda e:print(str(e)))
        page.goto(base)
        page.locator(".overview-grid").first.wait_for()
        assert "undefined" not in page.locator("body").inner_text()
        page.screenshot(path=output/f"console-{theme}.png",animations="disabled")
        page.set_viewport_size({"width":390,"height":860})
        assert page.evaluate('document.documentElement.scrollWidth')<=390
        page.close()
    browser.close()
