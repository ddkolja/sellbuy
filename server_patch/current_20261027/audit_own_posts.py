import asyncio
import os
import sqlite3
import tempfile
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
POSTS = (392, 388, 381, 380, 379, 374)


async def main():
    handle, session = tempfile.mkstemp(prefix='veranda_posts_', suffix='.session')
    os.close(handle)
    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        entity = await client.get_entity(-1003263387081)
        for post_id in POSTS:
            msg = await client.get_messages(entity, ids=post_id)
            print('\nPOST', post_id, (msg.message if msg else '')[:1500])
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass


asyncio.run(main())
