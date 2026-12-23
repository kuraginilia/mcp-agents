from lite.service import WeatherService
from shared.web import create_app

app = create_app('lite', WeatherService())
