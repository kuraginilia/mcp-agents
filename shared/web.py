import asyncio
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from shared.config import ROOT

class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    broken: bool = False

class Confirmation(BaseModel):
    token: str

def create_app(kind, service):
    sessions = {}
    app = FastAPI(title=f'ДЗ 9 · {kind.upper()}')
    app.mount('/assets', StaticFiles(directory=ROOT / 'shared/static'), name='assets')

    def session(request, response):
        sid = request.cookies.get(f'{kind}_session')
        if sid not in sessions:
            if len(sessions) >= 200:
                raise HTTPException(503, 'Слишком много сессий; перезапустите учебное приложение.')
            sid = str(uuid.uuid4())
            sessions[sid] = {'history': [], 'messages': [], 'logs': [], 'pending': None, 'lock': asyncio.Lock()}
            response.set_cookie(f'{kind}_session', sid, httponly=True, samesite='strict')
        return sessions[sid]

    def payload(state, **extra):
        p = state['pending']
        public = {k: p[k] for k in ('token', 'id', 'client', 'old', 'new')} if p else None
        return {'messages': state['messages'], 'logs': state['logs'], 'pending': public, **extra}

    @app.get('/')
    async def index():
        return FileResponse(ROOT / 'shared/static/index.html')

    @app.get('/api/state')
    async def get_state(request: Request, response: Response):
        state = session(request, response)
        return payload(state, kind=kind)

    @app.post('/api/chat')
    async def chat(body: Chat, request: Request, response: Response):
        state = session(request, response)
        async with state['lock']:
            try:
                if kind == 'lite': await service.chat(state, body.message, body.broken)
                else: await service.chat(state, body.message)
            except Exception as exc:
                state['messages'].append({'role': 'assistant', 'text': f'Операция не подтверждена: {exc}'})
            return payload(state)

    if kind == 'pro':
        @app.get('/api/table')
        async def table(request: Request, response: Response):
            state = session(request, response)
            try:
                rows = await service.table(state['logs'])
                return payload(state, rows=rows)
            except Exception as exc:
                return payload(state, rows=[], error=f'Не удалось прочитать Excel через MCP: {exc}')

        @app.post('/api/confirm')
        async def confirm(body: Confirmation, request: Request, response: Response):
            state = session(request, response)
            async with state['lock']:
                try: await service.confirm(state, body.token)
                except Exception as exc:
                    state['messages'].append({'role': 'assistant', 'text': f'Изменение не подтверждено: {exc}'})
                return payload(state)

        @app.post('/api/cancel')
        async def cancel(request: Request, response: Response):
            state = session(request, response)
            async with state['lock']:
                state['pending'] = None
                state['messages'].append({'role': 'assistant', 'text': 'Изменение отменено.'})
                return payload(state)

    return app
