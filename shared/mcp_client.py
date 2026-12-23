"""MCP clients only. This project does not implement an MCP server."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sys
import httpx2
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

WEATHER_URL = 'https://weather.chukai.io/mcp'
BROKEN_URL = 'http://127.0.0.1:1/mcp'

@asynccontextmanager
async def mcp_errors():
    try:
        yield
    except ExceptionGroup as group:
        error = group
        while isinstance(error, ExceptionGroup) and len(error.exceptions) == 1:
            error = error.exceptions[0]
        raise error from None

class MCP:
    def __init__(self, session, logs):
        self.session, self.logs = session, logs

    async def tools(self):
        tools, cursor = [], None
        from mcp.types import PaginatedRequestParams
        while True:
            result = await self.session.list_tools(params=PaginatedRequestParams(cursor=cursor) if cursor else None)
            tools.extend(result.tools)
            cursor = result.next_cursor
            if not cursor:
                return tools

    async def call(self, name, args, city=None):
        entry = {'time': datetime.now(timezone.utc).isoformat(), 'tool': name,
                 'city': city, 'parameters': args, 'ok': False}
        self.logs.append(entry)
        try:
            result = await self.session.call_tool(name, args)
            data = result.structured_content
            if data is None:
                texts = [c.text for c in result.content if c.type == 'text']
                try:
                    data = json.loads('\n'.join(texts))
                except (ValueError, TypeError):
                    data = {'text': '\n'.join(texts)}
            entry['result'] = data
            if result.is_error:
                raise ValueError(json.dumps(data, ensure_ascii=False))
            if data in (None, {}, [], ''):
                raise ValueError('MCP вернул пустые данные')
            entry['ok'] = True
            return data
        except Exception as exc:
            entry['error'] = str(exc)
            raise

@asynccontextmanager
async def weather(logs, broken=False):
    url = BROKEN_URL if broken else WEATHER_URL
    async with mcp_errors(), httpx2.AsyncClient(timeout=15) as http:
        async with streamable_http_client(url, http_client=http) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=20) as session:
                await session.initialize()
                yield MCP(session, logs)

@asynccontextmanager
async def excel(folder: Path, logs):
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    executable = Path(sys.executable).parent / ('excel-mcp-server.exe' if os.name == 'nt' else 'excel-mcp-server')
    # Do not pass OpenAI credentials to the subprocess. Ignore inherited Excel settings.
    env = {k: v for k, v in os.environ.items() if not k.startswith(('OPENAI_', 'EXCEL_', 'FASTMCP_'))}
    params = StdioServerParameters(command=str(executable),
        args=['stdio', '--allow-dir', str(folder), '--tools', 'workbooks,data', '--log-level', 'ERROR'],
        env=env, cwd=str(folder))
    async with mcp_errors(), stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=30) as session:
            await session.initialize()
            yield MCP(session, logs)
