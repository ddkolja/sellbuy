import asyncio
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
GROUPS = json.loads(Path('/opt/veranda-product-scout/sources.json').read_text())['seller_groups']


async def main():
    fd, session = tempfile.mkstemp(prefix='case_groups_', suffix='.session')
    os.close(fd)
    source = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    target = sqlite3.connect(session)
    source.backup(target)
    source.close()
    target.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        for group in GROUPS:
            if not group['enabled']:
                continue
            files = []
            try:
                async for message in client.iter_messages(group['id'], limit=100):
                    name = getattr(message.file, 'name', '') if message.file else ''
                    if name and name.lower().endswith(('.xlsx', '.xls', '.xlsm')):
                        files.append((message.id, message.date.date().isoformat(), name))
            except Exception as exc:
                print('ERROR', group['title'], str(exc)[:100])
                continue
            print('GROUP', group['title'], 'FILES', len(files))
            for record in files[:8]:
                print('FILE', *record)
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try:
                os.unlink(session + suffix)
            except FileNotFoundError:
                pass


asyncio.run(main())
