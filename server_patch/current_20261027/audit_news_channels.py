"""Read public channel posts to design a narrow Veranda news filter."""
import asyncio
import os
import sqlite3
import tempfile
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
CHANNELS = (('Wylsared', 36404), ('naebnet', 17700))


async def main():
    handle, session = tempfile.mkstemp(prefix='veranda_news_audit_', suffix='.session')
    os.close(handle)
    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        for username, example_id in CHANNELS:
            try:
                entity = await client.get_entity(username)
                print('CHANNEL', username, entity.id, getattr(entity, 'title', ''))
                example = await client.get_messages(entity, ids=example_id)
                print('EXAMPLE', example_id, (example.message if example else 'MISSING')[:700])
                async for message in client.iter_messages(entity, limit=25):
                    print('POST', username, message.id, message.date.isoformat(),
                          (message.message or '').replace('\n', ' ')[:330])
            except Exception as exc:
                print('ERROR', username, type(exc).__name__, str(exc)[:160])
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass


asyncio.run(main())
