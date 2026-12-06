"""Read-only inventory of recent supplier spreadsheet attachments."""
import asyncio
import os
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH
from scout import ACCESSORY_GROUPS, OTHER_PRODUCT_GROUPS, TARGET_GROUP


async def main():
    source = Path('/root/sellbuybot/sessions/user_5740007734.session')
    handle, session = tempfile.mkstemp(prefix='veranda_excel_audit_', suffix='.session')
    os.close(handle)
    src = sqlite3.connect(f'file:{source}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close()
    dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        found = []
        groups = 0
        for dialog in await client.get_dialogs(limit=None):
            if not (dialog.is_group or dialog.is_channel):
                continue
            if dialog.id not in ACCESSORY_GROUPS | OTHER_PRODUCT_GROUPS | {TARGET_GROUP}:
                continue
            groups += 1
            print('SCAN', dialog.id, dialog.name, flush=True)
            async for message in client.iter_messages(dialog.entity, limit=80):
                file = message.file
                name = getattr(file, 'name', '') or ''
                if name.lower().endswith(('.xlsx', '.xls', '.xlsm', '.csv')):
                    found.append((dialog.id, dialog.name, message.id, name, message.date.isoformat(),
                                  getattr(file, 'size', 0)))
                    print('FILE', found[-1], flush=True)
        print('GROUPS', groups, 'FILES', len(found))
        print('EXTENSIONS', Counter(Path(item[3]).suffix.lower() for item in found))
        for row in sorted(found, key=lambda x: x[4], reverse=True)[:80]:
            print('\t'.join(map(str, row)))
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try:
                os.unlink(session + suffix)
            except FileNotFoundError:
                pass


asyncio.run(main())
