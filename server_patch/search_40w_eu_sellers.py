"""Read-only search for Apple's 40W Dynamic adapter in approved seller groups."""

import asyncio
import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telethon import TelegramClient

from config import API_ID, API_HASH


SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
GROUPS = json.loads(Path('/opt/veranda-product-scout/sources.json').read_text())['seller_groups']
CUTOFF = datetime.now(timezone.utc) - timedelta(days=45)
MODEL_RE = re.compile(r'(?:40\s*(?:w|вт)|dynamic|динамическ|mgtu4zm|mgtv4b)', re.I)
SPECIFIC_RE = re.compile(r'(?:dynamic|динамическ|60\s*(?:w|вт)|mgtu4zm|mgtv4b)', re.I)


async def main():
    fd, session = tempfile.mkstemp(prefix='eu_40w_search_', suffix='.session')
    os.close(fd)
    source = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    target = sqlite3.connect(session)
    source.backup(target)
    source.close()
    target.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        dialogs = {d.id: d for d in await client.get_dialogs(limit=None)}
        scanned = 0
        matches = 0
        for group in GROUPS:
            if not group.get('enabled'):
                continue
            dialog = dialogs.get(group['id'])
            if not dialog:
                print('UNAVAILABLE', group['title'])
                continue
            n = 0
            try:
                async for message in client.iter_messages(dialog.entity, limit=1000):
                    if message.date < CUTOFF:
                        break
                    n += 1
                    body = message.message or ''
                    if MODEL_RE.search(body) and SPECIFIC_RE.search(body):
                        link = f"https://t.me/c/{str(group['id']).removeprefix('-100')}/{message.id}"
                        print('MATCH', group['title'], message.date.isoformat(), link,
                              re.sub(r'\s+', ' ', body)[:380])
                        matches += 1
            except Exception as exc:
                print('ERROR', group['title'], type(exc).__name__, str(exc)[:90])
            scanned += 1
            print('SCANNED', group['title'], n)
        print('TOTAL', scanned, matches)
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try:
                os.unlink(session + suffix)
            except FileNotFoundError:
                pass


asyncio.run(main())
