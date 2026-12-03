import asyncio
import os
import sqlite3
import tempfile
from pathlib import Path
from io import BytesIO
from telethon import TelegramClient
from openpyxl import load_workbook
from config import API_ID, API_HASH
from case_excel import parse_case_excel_bytes

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
CHAT_ID = -1002420121778
NAMES = ('CASE PRICE', 'BASEUS BENKS', 'Продукция_IP18', 'MOSBROS', 'HOCO  CASE')

async def main():
    fd, session = tempfile.mkstemp(prefix='case_layout_', suffix='.session')
    os.close(fd)
    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        picked = {}
        async for message in client.iter_messages(CHAT_ID, limit=60):
            name = (getattr(message.file, 'name', '') or '') if message.file else ''
            for prefix in NAMES:
                if prefix.lower() in name.lower() and prefix not in picked:
                    picked[prefix] = (message, name)
        for prefix, (message, name) in picked.items():
            data = await client.download_media(message, file=bytes)
            print('\nFILE', name, len(data))
            parsed = parse_case_excel_bytes(data, name, 'П43-45')
            print('EXACT_CASES', len(parsed), [(x['sku'], x['full_name']) for x in parsed[:5]])
            wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
            for ws in wb.worksheets[:3]:
                print('SHEET', ws.title, ws.max_row, ws.max_column)
                for row in list(ws.iter_rows(values_only=True))[:17]:
                    print('ROW', [str(cell).replace('\n', ' ')[:75] if cell is not None else '' for cell in row[:9]])
            wb.close()
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass

asyncio.run(main())
