from contextlib import asynccontextmanager
from types import SimpleNamespace
import pytest
from lite.service import WeatherService
from tests.fakes import ScriptedModel, call, text, state

def geo(name): return call('geocode_location', {'name': name, 'language': 'ru'})
def forecast(lat): return call('get_weather_forecast', {'latitude': lat, 'longitude': 50, 'wind_speed_unit': 'ms', 'current_weather': True})

def connector(mode='ok'):
    @asynccontextmanager
    async def connect(logs, broken=False):
        if broken: raise ConnectionError('offline')
        class FakeMCP:
            async def tools(self):
                return [SimpleNamespace(name=n, description=n, input_schema={'type': 'object'}) for n in ('geocode_location', 'get_weather_forecast')]
            async def call(self, name, args, city=None):
                if mode == 'error': raise ValueError('server error')
                if mode == 'empty': return {}
                if name == 'geocode_location':
                    result = {'results': [{'name': args['name'], 'latitude': 55 if args['name'] == 'Казань' else 56, 'longitude': 50}]}
                else:
                    result = {'current_weather': {'temperature': -7, 'windspeed': 2, 'weathercode': 71, 'time': '2026-12-23T12:00'}}
                    if mode == 'partial': result['current_weather']['temperature'] = None
                logs.append({'tool': name, 'parameters': args, 'city': city, 'ok': True, 'result': result})
                return result
        yield FakeMCP()
    return connect

async def test_history_new_city_and_evidence_gate():
    st = state()
    model = ScriptedModel(geo('Екатеринбург'), forecast(56), text('Враньё: +99 градусов'),
                          geo('Казань'), forecast(55), text('Враньё: +99 градусов'))
    s = WeatherService(model, connector())
    a = await s.chat(st, 'Какая сейчас погода в Екатеринбурге?')
    b = await s.chat(st, 'А в Казани?')
    assert 'Екатеринбург' in a and 'Казань' in b
    assert '-7 °C' in b and '2 м/с' in b and 'снег' in b and '99' not in b
    assert any(x.get('content') == 'Какая сейчас погода в Екатеринбурге?' for x in model.seen[3])
    assert len([l for l in st['logs'] if l['tool'] == 'get_weather_forecast']) == 2
    # Previous successful weather does not authorize weather prose next turn.
    s.model = ScriptedModel(text('Казань: +99 °C'))
    assert '99' not in await s.chat(st, 'Ещё раз')

@pytest.mark.parametrize('mode', ['empty', 'error', 'partial'])
async def test_server_errors_never_report_weather(mode):
    s = WeatherService(ScriptedModel(geo('Казань'), forecast(55), text('+99 °C')), connector(mode))
    answer = await s.chat(state(), 'Погода в Казани')
    assert 'сообщить не могу' in answer and '99' not in answer and '°C' not in answer

async def test_no_mcp_and_broken_url():
    s = WeatherService(ScriptedModel(text('Казань: +99 °C')), connector())
    assert '99' not in await s.chat(state(), 'Погода')
    assert 'сообщить не могу' in await s.chat(state(), 'Погода', broken=True)

@pytest.mark.live
async def test_live_remote_mcp():
    from shared.mcp_client import weather
    logs = []
    async with weather(logs) as mcp:
        names = {t.name for t in await mcp.tools()}
        assert {'geocode_location', 'get_weather_forecast'} <= names
        for city in ('Екатеринбург', 'Казань'):
            data = await mcp.call('geocode_location', {'name': city, 'language': 'ru', 'count': 1}, city)
            location = data['results'][0]
            result = await mcp.call('get_weather_forecast', {'latitude': location['latitude'], 'longitude': location['longitude'],
                'current_weather': True, 'temperature_unit': 'celsius', 'wind_speed_unit': 'ms', 'forecast_days': 1}, city)
            assert isinstance(result['current_weather']['temperature'], (int, float))
            assert result['current_weather']['windspeed'] is not None
    with pytest.raises(Exception):
        async with weather([], broken=True): pass
