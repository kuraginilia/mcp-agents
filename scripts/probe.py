"""Real MCP discovery; no OpenAI key needed."""
import asyncio
import json
import sys
from pathlib import Path
from contextlib import AsyncExitStack
import httpx2
from mcp import ClientSession
from mcp.types import PaginatedRequestParams
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shared.mcp_client import excel

async def probe(kind):
    out = ROOT / kind / 'mcp-tools.json'
    try:
        async with AsyncExitStack() as stack:
            if kind == 'lite':
                http = await stack.enter_async_context(httpx2.AsyncClient(timeout=20))
                streams = await stack.enter_async_context(streamable_http_client('https://weather.chukai.io/mcp', http_client=http))
                session = await stack.enter_async_context(ClientSession(streams[0], streams[1], read_timeout_seconds=25))
                init = await session.initialize()
                tools, cursor = [], None
                while True:
                    listing = await session.list_tools(params=PaginatedRequestParams(cursor=cursor) if cursor else None)
                    tools.extend(listing.tools)
                    cursor = listing.next_cursor
                    if not cursor: break
                server = init.server_info.model_dump()
            else:
                from importlib.metadata import version
                mcp = await stack.enter_async_context(excel(ROOT / 'pro/data', []))
                tools = await mcp.tools()
                server = {'name': 'excel-mcp-server', 'version': version('excel-mcp-server')}
            result = {'available': True, 'server': server, 'tools': [t.model_dump() for t in tools]}
    except Exception as exc:
        result = {'available': False, 'error': repr(exc)}
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'available': result['available'], 'tools': [t['name'] for t in result.get('tools', [])], 'error': result.get('error')}, ensure_ascii=True, indent=2))

if __name__ == '__main__':
    asyncio.run(probe(sys.argv[1] if len(sys.argv) > 1 else 'lite'))
