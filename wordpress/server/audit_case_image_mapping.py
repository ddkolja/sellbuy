"""Count exact SKU-to-embedded-image matches in the latest case workbooks."""
import asyncio
import io
import os
import sqlite3
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

sys.path.insert(0, '/root/sellbuybot')
from case_excel import parse_case_excel_bytes
from config import API_ID, API_HASH
from openpyxl import load_workbook
from telethon import TelegramClient

CHAT = -1001751022775
IDS = (6101, 6102, 6103, 6104, 6105)
SESSION = '/root/sellbuybot/sessions/user_5740007734.session'
NS = {'x': 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'p': 'http://schemas.openxmlformats.org/package/2006/relationships'}


def image_rows(data):
    found = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        drawings = [n for n in archive.namelist() if n.startswith('xl/drawings/drawing') and n.endswith('.xml')]
        for drawing in drawings:
            part = PurePosixPath(drawing)
            relfile = str(part.parent / '_rels' / (part.name + '.rels'))
            if relfile not in archive.namelist():
                continue
            relations = ET.fromstring(archive.read(relfile))
            targets = {rel.attrib['Id']: rel.attrib['Target'] for rel in relations}
            root = ET.fromstring(archive.read(drawing))
            for anchor in root:
                row = anchor.find('x:from/x:row', NS)
                blip = anchor.find('.//a:blip', NS)
                if row is None or blip is None:
                    continue
                rel = blip.attrib.get('{' + NS['r'] + '}embed')
                if rel in targets:
                    found[int(row.text) + 1] = targets[rel]
    return found


async def main():
    fd, copy = tempfile.mkstemp(prefix='case_image_audit_', suffix='.session')
    os.close(fd)
    with sqlite3.connect(f'file:{SESSION}?mode=ro', uri=True) as src:
        with sqlite3.connect(copy) as dst:
            src.backup(dst)
    client = TelegramClient(copy, API_ID, API_HASH)
    try:
        await client.connect()
        for mid in IDS:
            message = await client.get_messages(CHAT, ids=mid)
            data = await client.download_media(message, file=bytes)
            parsed = parse_case_excel_bytes(data, message.file.name, 'Профи ОПТ')
            rows = image_rows(data)
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            sheet = book.worksheets[0]
            skus = {str(row[0]).strip(): index for index, row in enumerate(sheet.iter_rows(values_only=True), 1)
                    if row and row[0] is not None}
            matched = [(item['sku'], skus.get(item['sku'])) for item in parsed]
            with_image = [x for x in matched if x[1] in rows]
            print(mid, message.file.name, 'parsed', len(parsed), 'images', len(rows),
                  'matched', len(with_image), 'missing_examples', [x for x in matched if x[1] not in rows][:4],
                  'image_examples', [(x[0], rows[x[1]]) for x in with_image[:2]])
            book.close()
    finally:
        await client.disconnect()
        for suffix in ('', '-journal', '-shm'):
            try:
                os.unlink(copy + suffix)
            except FileNotFoundError:
                pass


asyncio.run(main())
