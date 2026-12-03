"""Read-only count of images embedded in supplier case price workbooks."""
import asyncio
import io
import os
import sqlite3
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import openpyxl

sys.path.insert(0, '/root/sellbuybot')
from telethon import TelegramClient
from config import API_ID, API_HASH

SOURCE = Path('/root/sellbuybot/sessions/user_5740007734.session')
CHAT = -1001751022775
IDS = (6101, 6102, 6103, 6104, 6105)

async def main():
    fd, session = tempfile.mkstemp(prefix='case_media_', suffix='.session')
    os.close(fd)
    with sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True) as source, sqlite3.connect(session) as target:
        source.backup(target)
    client = TelegramClient(session, API_ID, API_HASH)
    try:
        await client.connect()
        for mid in IDS:
            message = await client.get_messages(CHAT, ids=mid)
            data = await client.download_media(message, file=bytes)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                media = [n for n in archive.namelist() if n.startswith('xl/media/') and not n.endswith('/')]
                drawings = [n for n in archive.namelist() if n.startswith('xl/drawings/drawing') and n.endswith('.xml')]
            print(mid, message.file.name, 'embedded_images', len(media), 'drawings', len(drawings))
            if not drawings:
                continue
            workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=False, data_only=True)
            for sheet in workbook:
                print('SHEET',sheet.title,'rows',sheet.max_row,'images',len(sheet._images))
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    root=ET.fromstring(archive.read(drawings[0]))
                ns={'x':'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing','a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
                for anchor in list(root)[:30]:
                    row_node=anchor.find('x:from/x:row',ns)
                    embeds=anchor.findall('.//a:blip',ns)
                    row=int(row_node.text)+1 if row_node is not None else 0
                    if not embeds: continue
                    nearby=[]
                    for i in range(max(1,row-1),min(sheet.max_row,row+3)+1):
                        parts=[str(sheet.cell(i,c).value or '')[:40] for c in range(1,min(sheet.max_column,6)+1)]
                        nearby.append((i,parts))
                    print('IMAGE_ANCHOR',row, embeds[0].get('{'+ns['r']+'}embed'),nearby)
    finally:
        await client.disconnect()
        for suffix in ('', '-journal', '-shm'):
            try: os.unlink(session + suffix)
            except FileNotFoundError: pass

asyncio.run(main())
