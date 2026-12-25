"""Browser checks for OAuth redirects that an HTTP-only client cannot validate."""

import base64
import hashlib
import os
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
import pytest

from .conftest import PASSWORD
from .test_http import server

playwright = pytest.importorskip('playwright.async_api')
_BROWSER_CACHE = Path.home() / '.cache/ms-playwright'


async def test_password_form_can_return_to_external_oauth_client(server):
    """The login page's CSP must not block the final cross-origin callback."""
    base = server()
    # A second real origin receives the final redirect. Browser request
    # interception does not consistently intercept HTTP redirect targets.
    redirect = server() + '/client-callback'
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    async with httpx.AsyncClient() as http:
        registration = await http.post(base + '/register', json={
            'client_name': 'Browser OAuth regression', 'redirect_uris': [redirect],
            'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'],
            'token_endpoint_auth_method': 'none',
        })
        assert registration.status_code == 201
        client_id = registration.json()['client_id']

    async with playwright.async_playwright() as runtime:
        executable = Path(runtime.chromium.executable_path)
        if not executable.exists():
            env_browser = os.getenv('MCP_TEST_BROWSER')
            if env_browser and Path(env_browser).exists():
                executable = Path(env_browser)
            else:
                # Reuse an existing headless installation when the Python package
                # and the cached browser have different release numbers.
                candidates = sorted(_BROWSER_CACHE.glob(
                    'chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell'))
                if not candidates:
                    pytest.skip('Install Chromium with: playwright install chromium')
                executable = candidates[-1]
        browser = await runtime.chromium.launch(executable_path=str(executable))
        try:
            page = await browser.new_page()
            csp_errors = []
            page.on('console', lambda msg: csp_errors.append(msg.text) if 'form-action' in msg.text else None)
            params = {
                'response_type': 'code', 'client_id': client_id, 'redirect_uri': redirect,
                'code_challenge': challenge, 'code_challenge_method': 'S256',
                'state': 'browser-state', 'scope': 'wps', 'resource': base + '/mcp',
            }
            await page.goto(base + '/authorize?' + urlencode(params))
            await page.locator('button[value=approve]').click()
            await page.locator('input[name=password]').fill(PASSWORD)
            await page.locator('button[type=submit]').click()
            try:
                await page.wait_for_url(redirect + '**', timeout=7000)
            except Exception:
                pytest.fail(f'Login remained at {urlparse(page.url).path}; browser CSP errors: {csp_errors}')
            query = parse_qs(urlparse(page.url).query)
            assert query['state'] == ['browser-state']
            assert not csp_errors
            async with httpx.AsyncClient() as http:
                tokens = await http.post(base + '/token', data={
                    'grant_type': 'authorization_code', 'client_id': client_id,
                    'code': query['code'][0], 'redirect_uri': redirect,
                    'code_verifier': verifier, 'resource': base + '/mcp',
                })
                assert tokens.status_code == 200
                assert tokens.json()['access_token']
        finally:
            await browser.close()
