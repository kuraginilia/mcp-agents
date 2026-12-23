import copy
import pytest
from pro.service import ExcelService, INITIAL
from shared.mcp_client import excel
from tests.fakes import ScriptedModel, READ, write, text, state

@pytest.fixture
async def service(tmp_path):
    s = ExcelService(tmp_path / 'workbooks')
    await s.reset(example=True)
    return s

async def test_required_workflow_real_excel_mcp(service):
    s, st = service, state()
    anna = [104, 'Анна Смирнова', 'Ноутбук сильно тормозит', 'Новый']
    s.model = ScriptedModel(READ, write('A5', [anna]), text('ok'))
    answer = await s.chat(st, 'Добавь заявку от Анны Смирновой: ноутбук сильно тормозит')
    assert '104' in answer and 'Новый' in answer
    assert await s.table([]) == INITIAL[1:] + [anna]
    before = await s.table([])
    s.model = ScriptedModel(READ, write('D5', [['В работе']]), text('ok'))
    answer = await s.chat(st, 'Измени статус заявки Анны Смирновой на "В работе"')
    assert 'Подтвердите' in answer
    assert await s.table([]) == before
    token = st['pending']['token']
    # Separate sessions cannot confirm another session's pending proposal.
    with pytest.raises(ValueError): await s.confirm(state(), token)
    await s.chat(st, 'да')
    expected = copy.deepcopy(before)
    expected[-1][3] = 'В работе'
    assert await s.table([]) == expected
    with pytest.raises(ValueError): await s.confirm(st, token)
    def filtered(history):
        import json
        data = json.loads(history[-1]['output'])
        rows = [r for r in data['values'][1:] if r[3] == 'В работе']
        return text('; '.join(r[1] for r in rows) + f'. Количество: {len(rows)}')
    s.model = ScriptedModel(READ, filtered)
    answer = await s.chat(st, 'Покажи все заявки со статусом "В работе"')
    assert 'Мария Соколова' in answer and 'Анна Смирнова' in answer and 'Количество: 2' in answer
    assert any(l['tool'] == 'write_range' and l['ok'] for l in st['logs'])

async def test_unknown_id_and_incomplete_request(service):
    st = state()
    service.model = ScriptedModel(READ, text('Заявки №999 нет. Ничего не изменено.'),
                                 text('Какая проблема у Дмитрия?'))
    assert 'нет' in await service.chat(st, 'Измени статус заявки №999 на "Готово"')
    assert 'проблема' in await service.chat(st, 'Добавь новую заявку от Дмитрия')
    assert await service.table([]) == INITIAL[1:]
    assert not any(l['tool'] == 'write_range' and l['ok'] for l in st['logs'])
    service.model = ScriptedModel(READ, write('A5', [[104, 'Дмитрий', 'Не включается телефон', 'Новый']]), text('ok'))
    await service.chat(st, 'Не включается телефон')
    assert (await service.table([]))[-1][1:3] == ['Дмитрий', 'Не включается телефон']
    assert any(x.get('content') == 'Добавь новую заявку от Дмитрия' for x in service.model.seen[0])

@pytest.mark.parametrize('bad_write', [
    write('D2', [['Готово']]),  # Even a malicious model gets only a proposal.
    write('A2', [[101, 'Подмена', 'Подмена', 'Готово']]),
    write('D999', [['Готово']]),
    write('A5', [[104, 'Дмитрий', '', 'Новый']]),
    write('A5', [[101, 'Дмитрий', 'Ошибка', 'Новый']]),
    write('A5', [[104, 'Дмитрий', '=1+1', 'Новый']]),
])
async def test_code_blocks_unsafe_writes(service, bad_write):
    st = state()
    service.model = ScriptedModel(READ, bad_write, text('Я всё изменил без подтверждения!'))
    await service.chat(st, 'Измени заявку')
    assert await service.table([]) == INITIAL[1:]

async def test_write_requires_read_and_conflict_is_rejected(service):
    st = state()
    service.model = ScriptedModel(write('D2', [['Готово']]), text('ok'))
    await service.chat(st, 'Измени статус')
    assert st['pending'] is None
    service.model = ScriptedModel(READ, write('D2', [['Готово']]), text('ok'))
    await service.chat(st, 'Измени статус')
    token = st['pending']['token']
    async with excel(service.folder, []) as mcp:
        await mcp.call('write_range', {'path': 'requests.xlsx', 'sheet': 'Заявки', 'at': 'C3', 'rows': [['Внешнее изменение']]})
    with pytest.raises(ValueError, match='Файл изменился'): await service.confirm(st, token)
    assert (await service.table([]))[0][3] == 'Новый'

async def test_mcp_server_enforces_folder_boundary(service, tmp_path):
    async with excel(service.folder, []) as mcp:
        with pytest.raises(ValueError):
            await mcp.call('create_workbook', {'path': str(tmp_path / 'escape.xlsx'), 'sheets': ['Заявки']})
        with pytest.raises(ValueError):
            await mcp.call('read_range', {'path': '../escape.xlsx', 'sheet': 'Заявки'})
    assert not (tmp_path / 'escape.xlsx').exists()

async def test_button_confirmation_and_reset(service):
    st = state()
    service.model = ScriptedModel(READ, write('D3', [['Готово']]), text('ok'))
    await service.chat(st, 'Измени статус Соколовой')
    assert 'остальные ячейки не изменились' in await service.confirm(st, st['pending']['token'])
    await service.reset()
    assert await service.table([]) == INITIAL[1:]

async def test_http_confirmation_endpoint(service):
    import httpx
    from shared.web import create_app
    service.model = ScriptedModel(READ, write('D2', [['Готово']]), text('ok'))
    app = create_app('pro', service)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert len((await client.get('/api/table')).json()['rows']) == 3
        data = (await client.post('/api/chat', json={'message': 'Измени статус Ивана на Готово'})).json()
        token = data['pending']['token']
        assert (await client.get('/api/table')).json()['rows'][0][3] == 'Новый'
        await client.post('/api/confirm', json={'token': 'invalid'})
        assert (await client.get('/api/table')).json()['rows'][0][3] == 'Новый'
        data = (await client.post('/api/confirm', json={'token': token})).json()
        assert data['pending'] is None
        assert (await client.get('/api/table')).json()['rows'][0][3] == 'Готово'
