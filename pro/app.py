from pro.service import ExcelService
from shared.web import create_app

app = create_app('pro', ExcelService())
