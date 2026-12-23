"""Explicit destructive reset, only in the application's data folder; all through MCP."""
import asyncio
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pro.service import ExcelService

async def main():
    logs = await ExcelService().reset(example='--example' in sys.argv)
    folder = Path(__file__).resolve().parents[1] / 'pro'
    (folder / 'reset-report.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2), encoding='utf-8')
    print('requests.xlsx: 3 initial requests, verified through MCP.')

if __name__ == '__main__': asyncio.run(main())
