"""Fetch Veranda's own public channel photos for visual catalog review."""
import asyncio
import os
import sqlite3
import tempfile
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
DEST = Path('/tmp/veranda-community-media')
POSTS = (392, 391, 390, 389, 388, 387, 382)


async def main():
    DEST.mkdir(mode=0o755, exist_ok=True)
    handle, session = tempfile.mkstemp(prefix='veranda_media_', suffix='.session')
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
            if not msg or not msg.photo:
                print(post_id, 'no photo')
                continue
            path = await client.download_media(msg.photo, file=str(DEST / f'post-{post_id}.jpg'))
            if path:
                os.chmod(path, 0o644)
                print(post_id, path, Path(path).stat().st_size, (msg.message or '')[:85].replace('\n',' '))
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass


asyncio.run(main())
