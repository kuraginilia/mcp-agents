import asyncio
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.mcp_client import weather

async def main():
    logs = []
    async with weather(logs) as m:
        geo = await m.call('geocode_location', {'name': 'Екатеринбург', 'language': 'ru', 'count': 1})
        print(json.dumps(geo, ensure_ascii=True))
        location = geo['results'][0]
        result = await m.call('get_weather_forecast', {'latitude': location['latitude'], 'longitude': location['longitude'], 'current_weather': True, 'wind_speed_unit': 'ms', 'forecast_days': 1})
        print(json.dumps(result, ensure_ascii=True))
    Path('lite/live-probe.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2), encoding='utf-8')

asyncio.run(main())
