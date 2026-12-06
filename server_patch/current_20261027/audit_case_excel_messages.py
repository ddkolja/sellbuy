import asyncio
import os
import sqlite3
import tempfile
from io import BytesIO
from pathlib import Path

from telethon import TelegramClient
from config import API_ID, API_HASH
from parser_module import parse_excel_bytes

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
CHAT_ID = -1002420121778

async def main():
    fd, session = tempfile.mkstemp(prefix='case_audit_', suffix='.session')
    os.close(fd)
    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    dst = sqlite3.connect(session)
    src.backup(dst)
    src.close(); dst.close()
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        files = []
        async for message in client.iter_messages(CHAT_ID, limit=160):
            name = getattr(message.file, 'name', '') if message.file else ''
            if name and name.lower().endswith(('.xlsx', '.xls', '.xlsm')):
                print('FILE', message.id, message.date.isoformat(), repr(name), 'bytes', getattr(message.file, 'size', 0))
                files.append((message, name))
        print('XLS_FILES', len(files))
        likely = next(((m, n) for m, n in files if any(t in n.lower() for t in ('чех', 'case', 'benks', 'hoco'))), None)
        if likely:
            message, name = likely
            data = await client.download_media(message, file=bytes)
            print('DOWNLOAD', name, len(data))
            items = parse_excel_bytes(BytesIO(data), supplier='case-audit')
            print('PARSED_ROWS', len(items))
            for item in items[:12]:
                print('ROW', repr(item.get('sku')), repr(item.get('full_name')),
                      item.get('supplier_price'), item.get('our_price'))
    finally:
        await client.disconnect()
        for suffix in ('', '-journal'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass

asyncio.run(main())
