import sys

import uvicorn

from app.main import create_app
from app.settings import Settings, SettingsError

try:
    settings = Settings.load()
except SettingsError as error:
    sys.exit(f"Settings problem: {error}")
uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
