"""Playwright checks against real model + real MCP. No production substitutions."""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shared.config import api_key, MODEL
from shared.mcp_client import excel
from pro.service import ExcelService, HEADERS, INITIAL

def run_mcp(coroutine_factory):
    # Playwright's sync API owns an event loop in this thread. Keep an independent
    # MCP client's loop in another thread; the actual stdio server is unchanged.
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coroutine_factory())).result(timeout=90)

def run(kind, channel='msedge'):
    api_key()  # Fail before launching anything if .env is empty.
    port = 8020 if kind == 'lite' else 8021
    url = f'http://127.0.0.1:{port}'
    shots = ROOT / kind / 'screenshots'
    shots.mkdir(parents=True, exist_ok=True)
    # Do not silently use an unrelated or previously started server.
    import socket
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1', port)) == 0:
            raise RuntimeError(f'Порт {port} занят. Остановите приложение перед E2E.')
    if kind == 'pro': asyncio.run(ExcelService().reset())
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    log = (shots / 'server.log').open('w', encoding='utf-8')
    server = subprocess.Popen([sys.executable, '-m', 'uvicorn', f'{kind}.app:app', '--host', '127.0.0.1', '--port', str(port)],
                              cwd=ROOT, stdout=log, stderr=log, creationflags=flags)
    report = {'kind': kind, 'model': MODEL, 'real_model': True, 'real_mcp': True, 'passed': False,
              'started_at': datetime.now(timezone.utc).isoformat(), 'steps': []}
    try:
        for _ in range(120):
            if server.poll() is not None: raise RuntimeError('Сервер завершился; см. server.log')
            try:
                if httpx.get(url + '/api/state', timeout=1).is_success: break
            except httpx.HTTPError: pass
            time.sleep(.25)
        else: raise RuntimeError('Не дождались старта сервера')
        with sync_playwright() as pw:
            options = {'headless': True}
            if channel != 'chromium': options['channel'] = channel
            browser = pw.chromium.launch(**options)
            page = browser.new_page(viewport={'width': 1440, 'height': 1050}, device_scale_factor=1)
            page.goto(url)
            expect(page.locator('#title')).to_contain_text(kind.upper())
            def shot(name):
                # Render the actual current server state and expose tool arguments/results.
                page.evaluate("async () => render(await (await fetch('/api/state')).json())")
                page.locator('#logs').evaluate('''(logs) => {
                    const items = [...logs.querySelectorAll('details')];
                    const write = items.findIndex(item => item.querySelector('summary').textContent.includes('write_range'));
                    const start = write >= 0 ? write : 0;
                    items.forEach((item, i) => { item.open = i === start || i === start + 1; });
                    logs.scrollTop = 0;
                    if (items[start]) logs.scrollTop += items[start].getBoundingClientRect().top - logs.getBoundingClientRect().top;
                }''')
                page.screenshot(path=str(shots / f'{name}.png'), full_page=True)
            def send(message):
                previous = len(page.request.get(url + '/api/state').json()['logs'])
                page.locator('#message').fill(message)
                with page.expect_response(lambda r: r.url.endswith('/api/chat') and r.request.method == 'POST', timeout=180000) as event:
                    page.locator('#send').click()
                data = event.value.json()
                expect(page.locator('#send')).to_be_enabled(timeout=180000)
                report['steps'].append({'message': message, 'answer': data['messages'][-1]['text'],
                    'pending': data['pending'], 'logs': data['logs'], 'fresh_logs': data['logs'][previous:]})
                print(f'{kind}: step {len(report["steps"])} received', flush=True)
                return data
            def table(expected=None):
                # Read independently from the workbook through a real MCP subprocess,
                # and compare with the table API. Never read XLSX bytes in application/test code.
                rows = run_mcp(lambda: ExcelService().table([]))
                displayed = page.request.get(url + '/api/table').json()
                assert not displayed.get('error'), displayed.get('error')
                assert rows == displayed['rows'], 'UI API and independent MCP read differ'
                if expected is not None: assert rows == expected, f'Unexpected workbook contents: {rows}'
                if report['steps']: report['steps'][-1]['workbook'] = [HEADERS] + rows
                return rows
            def example(name, rows):
                async def create():
                    logs = []
                    async with excel(ROOT / 'pro/examples', logs) as mcp:
                        await mcp.call('create_workbook', {'path': name, 'sheets': ['Заявки'], 'overwrite': True})
                        await mcp.call('write_range', {'path': name, 'sheet': 'Заявки', 'at': 'A1', 'rows': [HEADERS] + rows})
                        data = await mcp.call('read_range', {'path': name, 'sheet': 'Заявки'})
                        assert data['values'] == [HEADERS] + rows
                    return logs
                report.setdefault('example_creation_mcp', []).extend(run_mcp(create))
            if kind == 'lite':
                for city, question in [('Екатеринбург', 'Какая сейчас погода в Екатеринбурге?'), ('Казань', 'А в Казани?')]:
                    previous = len(page.request.get(url + '/api/state').json()['logs'])
                    data = send(question)
                    assert city in data['messages'][-1]['text'] and '°C' in data['messages'][-1]['text']
                    assert 'м/с' in data['messages'][-1]['text']
                    fresh = data['logs'][previous:]
                    assert any(l['tool'] == 'geocode_location' and l['ok'] for l in fresh)
                    assert any(l['tool'] == 'get_weather_forecast' and l['city'] == city and l['ok'] for l in fresh)
                    shot('01-weather' if city == 'Екатеринбург' else '02-followup')
                page.locator('#broken').check()
                data = send('А в Москве?')
                answer = data['messages'][-1]['text']
                assert 'сообщить не могу' in answer and '°C' not in answer and 'м/с' not in answer
                shot('03-offline')
            else:
                expect(page.locator('#rows tr')).to_have_count(3, timeout=30000)
                report['initial_workbook'] = [HEADERS] + table(INITIAL[1:])
                example('before.xlsx', INITIAL[1:])
                shot('00-initial')
                data = send('Добавь заявку от Анны Смирновой: ноутбук сильно тормозит')
                rows = table()
                assert len(rows) == 4 and rows[-1][0] == 104 and rows[-1][1] == 'Анна Смирнова' and rows[-1][3] == 'Новый'
                assert rows[:3] == INITIAL[1:]
                assert rows[-1][2].lower() == 'ноутбук сильно тормозит'
                shot('01-added')
                data = send('Измени статус заявки Анны Смирновой на "В работе"')
                assert data['pending'] and table(rows) == rows
                expect(page.locator('#confirmation')).to_be_visible()
                shot('02-confirmation')
                with page.expect_response(lambda r: r.url.endswith('/api/confirm'), timeout=180000) as event:
                    page.locator('#confirm').click()
                expect(page.locator('#send')).to_be_enabled(timeout=180000)
                data = event.value.json()
                report['steps'].append({'action': 'confirm_button', 'answer': data['messages'][-1]['text'], 'pending': data['pending'], 'logs': data['logs']})
                expected = [list(r) for r in rows]; expected[-1][3] = 'В работе'
                assert not data['pending'] and table(expected) == expected
                shot('03-verified')
                data = send('Покажи все заявки со статусом "В работе"')
                assert any(l['tool'] == 'read_range' and l['ok'] for l in report['steps'][-1]['fresh_logs'])
                answer = data['messages'][-1]['text']
                assert 'Соколова' in answer and 'Смирнова' in answer and '2' in answer
                assert len([r for r in table(expected) if r[3] == 'В работе']) == 2
                shot('04-filtered')
                data = send('Измени статус заявки №999 на "Готово"')
                assert any(l['tool'] == 'read_range' and l['ok'] for l in report['steps'][-1]['fresh_logs'])
                assert not data['pending'] and table(expected) == expected
                assert '999' in data['messages'][-1]['text']
                assert any(word in data['messages'][-1]['text'].lower() for word in ('нет', 'не найден', 'отсутств'))
                shot('05-not-found')
                data = send('Добавь новую заявку от Дмитрия')
                assert table(expected) == expected and not data['pending']
                assert '?' in data['messages'][-1]['text']
                assert any(word in data['messages'][-1]['text'].lower() for word in ('проблем', 'неисправ', 'случил', 'ремонт'))
                shot('06-clarification')
                example('after.xlsx', expected)
                # Check the alternative confirmation path as well.
                data = send('Измени статус заявки Анны Смирновой на "Готово"')
                assert data['pending'] and table(expected) == expected
                data = send('да')
                expected[-1][3] = 'Готово'
                assert table(expected) == expected and not data['pending']
                shot('07-word-confirmation')
                # Leave the workbook in the state required by the assignment.
                data = send('Измени статус заявки Анны Смирновой на "В работе"')
                assert data['pending'] and table(expected) == expected
                data = send('да')
                expected[-1][3] = 'В работе'
                assert table(expected) == expected and not data['pending']
                shot('08-final')
            report['passed'] = True
            report['completed_at'] = datetime.now(timezone.utc).isoformat()
            report['messages'] = data['messages']
            report['logs'] = data['logs']
            browser.close()
    except Exception as exc:
        report['error'] = str(exc)
        if 'page' in locals():
            try:
                report['failed_state'] = page.request.get(url + '/api/state').json()
                shot('failure')
            except Exception: pass
        raise
    finally:
        server.terminate()
        try: server.wait(timeout=15)
        except subprocess.TimeoutExpired: server.kill(); server.wait()
        log.close()
        (shots / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{kind}: real-model E2E passed; screenshots: {shots}')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('kind', choices=['lite', 'pro'])
    parser.add_argument('--channel', choices=['msedge', 'chrome', 'chromium'], default='msedge')
    args = parser.parse_args()
    run(args.kind, args.channel)
