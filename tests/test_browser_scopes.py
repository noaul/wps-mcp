"""Exercise independent folder editors through the actual Mail Hub-aligned console UI."""
import os
from pathlib import Path

import pytest

from .conftest import PASSWORD
from .test_http import server
from .test_console import console, _h
from .test_browser_oauth import _BROWSER_CACHE, playwright


async def test_console_saves_read_write_folders_independently(server, fake_cli):
    fake_cli.seed({"read": {"id": "read", "name": "Readable", "parent_id": "0", "type": "folder"},
                   "write": {"id": "write", "name": "Writable", "parent_id": "0", "type": "folder"}})
    base = server()
    async with console(base) as (http, csrf):
        await http.post('/admin/api/keys', headers=_h(csrf, base), json={
            'name': 'Browser scopes', 'access': {'mode': 'full'}})
        async with playwright.async_playwright() as runtime:
            executable = Path(runtime.chromium.executable_path)
            if not executable.exists():
                env_browser = os.getenv('MCP_TEST_BROWSER')
                if env_browser and Path(env_browser).exists():
                    executable = Path(env_browser)
                else:
                    candidates = sorted(_BROWSER_CACHE.glob('chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell'))
                    if not candidates:
                        pytest.skip('Install Chromium with: playwright install chromium')
                    executable = candidates[-1]
            browser = await runtime.chromium.launch(executable_path=str(executable))
            try:
                page = await browser.new_page()
                errors = []
                page.on('pageerror', lambda err: errors.append(str(err)))
                await page.goto(base + '/admin')
                await page.locator('input[name=password]').fill(PASSWORD)
                await page.locator('button[type=submit]').click()
                await page.locator('.nav-item').filter(has_text='客户端授权').click()
                row = page.locator('.client-row').filter(has_text='Browser scopes')
                await row.get_by_role('button', name='编辑权限').click()
                for title, folder in [('可读目录', 'Readable'), ('可写目录', 'Writable')]:
                    section = page.locator('section.scope-card').filter(has=page.get_by_role('heading', name=title, exact=True))
                    await section.get_by_role('button', name='指定文件夹', exact=True).click(timeout=3000)
                    await section.get_by_role('button', name='选择文件夹', exact=True).click()
                    await page.locator('#folder-select-all').click()
                    assert await page.locator('#folder-confirm').inner_text() == '确定（2）'
                    await page.locator('#folder-select-none').click()
                    assert await page.locator('#folder-confirm').inner_text() == '确定'
                    folder_row = page.locator('#folder-browser .row').filter(has_text=folder)
                    await folder_row.get_by_role('checkbox').check()
                    await page.locator('#folder-confirm').click()
                await page.get_by_role('button', name='保存授权', exact=True).click()
                await page.get_by_text('权限已应用，立即生效', exact=True).wait_for()
                await page.reload()
                await page.locator('.client-row').filter(has_text='Browser scopes').wait_for()
                access = (await http.get('/admin/api/credentials')).json()['keys'][0]['access']
                assert access['read_folders'] == [{'id': 'read', 'name': 'Readable'}]
                assert access['write_folders'] == [{'id': 'write', 'name': 'Writable'}]
                assert not errors
            finally:
                await browser.close()
