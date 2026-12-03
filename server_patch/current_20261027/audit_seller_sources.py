import asyncio
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH

async def main():
    ids = {item['id'] for item in json.loads(Path('/opt/veranda-product-scout/sources.json').read_text())['seller_groups']}
    fd, session = tempfile.mkstemp(prefix='seller_audit_', suffix='.session')
    os.close(fd)
    src = sqlite3.connect('file:/root/sellbuybot/sessions/user_5740007734.session?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        for dialog in await client.get_dialogs(limit=None):
            if dialog.id in ids:
                print(dialog.id, repr(dialog.name), 'group=', dialog.is_group, 'channel=', dialog.is_channel)
                ids.remove(dialog.id)
        print('MISSING', sorted(ids))
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass

asyncio.run(main())
