"""Локальный запуск webapp-сервера без бота (для разработки/превью)."""
import asyncio
import logging
from webapp_server import run_webapp_server

logging.basicConfig(level=logging.INFO)
asyncio.run(run_webapp_server(None, None))
