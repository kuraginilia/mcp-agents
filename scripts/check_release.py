"""Local publication gate. Never print any credential or matched secret text."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def audit():
    secret = (dotenv_values(ROOT / '.env').get('OPENAI_API_KEY') or '').strip()
    if not secret: raise ValueError('Project API key is missing')
    forbidden = {'.env', '.venv', '.uv-cache', 'test-results'}
    def scan(path, content):
        parts = Path(path).parts
        if forbidden.intersection(parts): raise ValueError(f'Excluded path entered Git: {path}')
        if secret.encode() in content or secret.encode('utf-16-le') in content:
            raise ValueError(f'Credential detected in {path}; value withheld')
        if re.search(rb'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}', content):
            raise ValueError(f'Possible credential detected in {path}; value withheld')
    # Check what would be added, then index and every committed tree.
    names = git('ls-files', '--cached', '--others', '--exclude-standard', '-z').decode().split('\0')
    for path in filter(None, names): scan(path, (ROOT / path).read_bytes())
    staged = git('ls-files', '-z').decode().split('\0')
    for path in filter(None, staged): scan(path, git('show', ':' + path))
    revisions = subprocess.run(['git', 'rev-list', '--all'], cwd=ROOT, capture_output=True)
    for revision in revisions.stdout.decode().splitlines():
        for entry in filter(None, git('ls-tree', '-r', '-z', revision).split(b'\0')):
            meta, name = entry.split(b'\t', 1)
            scan(name.decode(), git('cat-file', 'blob', meta.split()[2].decode()))
        message = git('show', '-s', '--format=%B', revision)
        if b'co-authored-by:' in message.lower(): raise ValueError('Unexpected Co-authored-by trailer')
    ignored = ['.env', '.venv/Scripts/python.exe', '.uv-cache/sentinel', 'test-results/sentinel']
    for path in ignored:
        if subprocess.run(['git', 'check-ignore', '-q', path], cwd=ROOT).returncode:
            raise ValueError(f'Ignore rule missing for {path}')
    print('Git worktree, index, history and ignore rules: no credentials or excluded paths detected.')

def gate():
    lite = json.loads((ROOT / 'lite/screenshots/report.json').read_text(encoding='utf-8'))
    pro = json.loads((ROOT / 'pro/screenshots/report.json').read_text(encoding='utf-8'))
    for report in (lite, pro):
        assert report['passed'] and report['real_model'] and report['real_mcp']
        assert report['model'] == 'gpt-6-luna'
    assert len(lite['steps']) == 3
    assert 'Екатеринбург' in lite['steps'][0]['answer'] and 'Казань' in lite['steps'][1]['answer']
    assert 'сообщить не могу' in lite['steps'][2]['answer']
    steps = pro['steps']
    assert len(steps) >= 7
    assert pro['initial_workbook'][1:] == steps[0]['workbook'][1:4]
    assert steps[0]['workbook'][-1][0] == 104 and steps[0]['workbook'][-1][3] == 'Новый'
    assert steps[1]['pending'] and steps[1]['workbook'] == steps[0]['workbook']
    assert not any(log['tool'] == 'write_range' and log['ok'] for log in steps[1]['fresh_logs'])
    expected = [list(row) for row in steps[0]['workbook']]
    expected[-1][3] = 'В работе'
    assert steps[2]['action'] == 'confirm_button' and not steps[2]['pending']
    for step in steps[2:7]: assert step['workbook'] == expected
    assert len([r for r in steps[3]['workbook'][1:] if r[3] == 'В работе']) == 2
    assert 'Соколова' in steps[3]['answer'] and 'Смирнова' in steps[3]['answer']
    assert '999' in steps[4]['answer'] and not steps[4]['pending']
    assert '?' in steps[5]['answer'] and not steps[5]['pending']
    for step in (steps[3], steps[4], steps[5]):
        assert not any(log['tool'] == 'write_range' and log['ok'] for log in step['fresh_logs'])
    for step in (steps[3], steps[4]):
        assert any(log['tool'] == 'read_range' and log['ok'] for log in step['fresh_logs'])
    assert steps[-1]['workbook'] == expected
    assert all((ROOT / 'pro/examples' / name).is_file() for name in ('before.xlsx', 'after.xlsx'))
    print('Publication gate: all required real-model / real-MCP scenarios passed.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--gate', action='store_true')
    args = parser.parse_args()
    audit()
    if args.gate: gate()
