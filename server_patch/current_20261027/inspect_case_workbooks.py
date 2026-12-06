"""Inspect several case price sheets without modifying Telegram or catalog."""
import asyncio
import os
import sqlite3
import tempfile
from io import BytesIO
from pathlib import Path

import openpyxl
from telethon import TelegramClient
from config import API_ID, API_HASH
from veranda_parser_module_candidate import parse_excel_bytes

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
CHAT = -1002420121778
IDS = (4060, 4062, 4066, 4068)


async def main():
    handle, session = tempfile.mkstemp(prefix='veranda_case_sheets_', suffix='.session')
    os.close(handle)
    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        entity = await client.get_entity(CHAT)
        for message_id in IDS:
            msg = await client.get_messages(entity, ids=message_id)
            if not msg or not msg.file:
                print('MISSING', message_id, flush=True)
                continue
            print('\nFILE', message_id, msg.file.name, msg.file.size, flush=True)
            raw = await client.download_media(msg, file=bytes)
            wb = openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=True)
            for ws in wb.worksheets:
                print('SHEET', ws.title, ws.max_row, ws.max_column, flush=True)
                for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 12), values_only=True):
                    values = [str(v or '')[:90] for v in row[:12]]
                    if any(values): print('ROW', values, flush=True)
                if message_id == 4066:
                    for row in ws.iter_rows(values_only=True):
                        if any('knight air c1' in str(v or '').lower() or
                               'armorgrid air c1' in str(v or '').lower() for v in row):
                            print('MATCH', [str(v or '')[:110] for v in row[:6]], flush=True)
            parsed = parse_excel_bytes(BytesIO(raw), supplier='case-audit')
            print('CURRENT_PARSER', len(parsed), parsed[:3], flush=True)
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass


asyncio.run(main())
