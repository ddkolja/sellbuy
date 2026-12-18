"""Вход в Telegram без интерактивного ввода (для запуска через `!` в Claude Code).

Шаг 1:  python tools/tg_login.py request        — Telegram шлёт код в приложение
Шаг 2:  python tools/tg_login.py code 12345     — вход по коду (сессия сохраняется)

Ключи и номер читаются из ~/.sellbuy-clients/.env:
    API_ID=...  API_HASH=...  PHONE=+375...  [PASSWORD=облачный пароль, если включён]
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

H = Path.home() / ".sellbuy-clients"
for line in (H / ".env").read_text().splitlines():
    k, sep, v = line.partition("=")
    if sep and k.strip() and not k.lstrip().startswith("#"):
        os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
STATE = H / "login_state.json"


async def main(mode: str, code: str | None):
    phone = os.environ["PHONE"]
    c = TelegramClient(str(H / "veranda"), int(os.environ["API_ID"]), os.environ["API_HASH"])
    await c.connect()
    if await c.is_user_authorized():
        me = await c.get_me()
        print(f"Уже вошли: {me.first_name} @{me.username}")
    elif mode == "request":
        sent = await c.send_code_request(phone)
        STATE.write_text(json.dumps({"hash": sent.phone_code_hash}))
        os.chmod(STATE, 0o600)
        print("Код отправлен: смотрите чат «Telegram» в приложении.")
    else:
        h = json.loads(STATE.read_text())["hash"]
        try:
            await c.sign_in(phone, code, phone_code_hash=h)
        except SessionPasswordNeededError:
            await c.sign_in(password=os.environ["PASSWORD"])
        me = await c.get_me()
        STATE.unlink(missing_ok=True)
        print(f"Вошли: {me.first_name} @{me.username} id={me.id}")
    await c.disconnect()


mode = sys.argv[1] if len(sys.argv) > 1 else "request"
asyncio.run(main(mode, sys.argv[2] if len(sys.argv) > 2 else None))
