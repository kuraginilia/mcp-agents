"""No-key browser smoke: actual FastAPI, actual Excel MCP, no model substitutes."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]

def main():
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        try:
            for kind, port in [('lite', 8020), ('pro', 8021)]:
                process = subprocess.Popen([sys.executable, '-m', 'uvicorn', f'{kind}.app:app', '--host', '127.0.0.1', '--port', str(port)],
                    cwd=ROOT, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    url = f'http://127.0.0.1:{port}'
                    for _ in range(120):
                        if process.poll() is not None: raise RuntimeError('Server exited')
                        try:
                            if httpx.get(url + '/api/state', timeout=1).is_success: break
                        except httpx.HTTPError: pass
                        time.sleep(.25)
                    else: raise RuntimeError('Server not ready')
                    page = browser.new_page(viewport={'width': 1440, 'height': 1050})
                    errors = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.goto(url)
                    expect(page.locator('#title')).to_contain_text(kind.upper())
                    if kind == 'pro':
                        expect(page.locator('#rows tr')).to_have_count(3, timeout=30000)
                        expect(page.locator('#rows')).to_contain_text('Мария Соколова')
                        page.locator('#refresh').click()
                        expect(page.locator('#refresh')).to_be_enabled(timeout=30000)
                    else:
                        page.locator('#broken').check()
                        page.locator('#message').fill('Какая погода в Москве?')
                        page.locator('#send').click()
                        expect(page.locator('#messages')).to_contain_text('Погоду сообщить не могу', timeout=30000)
                        page.reload()
                        expect(page.locator('#messages')).to_contain_text('Погоду сообщить не могу')
                    folder = ROOT / 'test-results' / 'smoke' / kind
                    folder.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(folder / 'smoke-no-key.png'), full_page=True)
                    page.set_viewport_size({'width': 390, 'height': 844})
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                    assert errors == [], errors
                    page.close()
                    print(f'{kind}: browser smoke passed')
                finally:
                    process.terminate()
                    try: process.wait(timeout=10)
                    except subprocess.TimeoutExpired: process.kill(); process.wait()
        finally: browser.close()

if __name__ == '__main__': main()
