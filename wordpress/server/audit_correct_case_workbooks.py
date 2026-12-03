"""Count exact case rows in the user-specified latest Excel batch."""
import asyncio
import os
import sqlite3
import sys
import tempfile
from io import BytesIO

sys.path.insert(0, '/root/sellbuybot')
from config import API_ID, API_HASH
from case_excel import parse_case_excel_bytes
from openpyxl import load_workbook
from telethon import TelegramClient

CHAT = -1001751022775
IDS = range(6101, 6107)
SOURCE = '/root/sellbuybot/sessions/user_5740007734.session'


async def main():
    fd, session = tempfile.mkstemp(prefix='case_workbook_audit_', suffix='.session')
    os.close(fd)
    with sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True) as source:
        with sqlite3.connect(session) as target:
            source.backup(target)
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        for mid in IDS:
            message = await client.get_messages(CHAT, ids=mid)
            if not message or not message.file:
                continue
            payload = await client.download_media(message, file=bytes)
            rows = parse_case_excel_bytes(payload, message.file.name, 'Профи ОПТ')
            book = load_workbook(BytesIO(payload), read_only=True, data_only=True)
            samples = []
            for sheet in book.worksheets[:2]:
                samples.append((sheet.title, [list(row)[:7] for row in sheet.iter_rows(min_row=5, max_row=14, values_only=True)]))
            book.close()
            print('FILE', mid, message.file.name, 'exact', len(rows), 'samples', samples)
            for item in rows[:3]:
                print('ITEM', item['sku'], item['full_name'], item['supplier_price'])
    finally:
        await client.disconnect()
        for suffix in ('', '-journal', '-shm'):
            try:
                os.unlink(session + suffix)
            except FileNotFoundError:
                pass


asyncio.run(main())
