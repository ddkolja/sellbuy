"""Read-only deep search of configured price chats for EU 40W adapter."""

import asyncio
import os
import re
import sqlite3
import tempfile
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH, PARSER_SOURCE_CHATS


SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
RE = re.compile(r'(?:40\s*[-–]?\s*60\s*[wвт]|40\s*[wвт].{0,50}dynamic|dynamic.{0,50}40\s*[wвт]|mgtu4zm|mgtv4b|40w dynamic)', re.I)


async def main():
    fd, session = tempfile.mkstemp(prefix='price_40w_search_', suffix='.session')
    os.close(fd)
    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        dialogs = {d.id: d for d in await client.get_dialogs(limit=None)}
        for group in PARSER_SOURCE_CHATS:
            gid = group['chat_id']
            dialog = dialogs.get(gid)
            if not dialog:
                print('UNAVAILABLE', group['title'])
                continue
            count = matches = 0
            try:
                async for msg in client.iter_messages(dialog.entity, limit=1000):
                    count += 1
                    body = msg.message or ''
                    if not RE.search(body):
                        continue
                    lines = body.splitlines()
                    hits = [line.strip()[:180] for line in lines if RE.search(line)]
                    link = f"https://t.me/c/{str(gid).removeprefix('-100')}/{msg.id}"
                    print('MATCH', group['title'], msg.date.isoformat(), link, ' | '.join(hits[:8]))
                    matches += 1
            except Exception as exc:
                print('ERROR', group['title'], type(exc).__name__, str(exc)[:90])
            print('SCANNED', group['title'], count, matches)
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass


asyncio.run(main())
