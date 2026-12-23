import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
# Exactly one explicit file; never search parent folders for credentials.
load_dotenv(ROOT / '.env', override=True)
MODEL = os.getenv('OPENAI_MODEL', 'gpt-6-luna')

def api_key():
    value = os.getenv('OPENAI_API_KEY', '').strip()
    if not value:
        raise ValueError('Впишите OPENAI_API_KEY в корневой .env и перезапустите приложение.')
    return value
