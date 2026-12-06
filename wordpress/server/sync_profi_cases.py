"""Refresh case SKUs from the latest Excel post of each family in Профи ОПТ.

An Excel price remains valid until a newer file for that family is published.
The Telegram post age alone never invalidates an unchanged workbook.
"""
import asyncio
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, '/root/sellbuybot')
from case_excel import parse_case_excel_bytes
from config import API_ID, API_HASH
from telethon import TelegramClient
sys.path.insert(0, '/root/pricebot')
from case_catalog import _device

CHAT = -1001751022775
SESSION = '/root/sellbuybot/sessions/user_5740007734.session'
TARGET = Path('/root/pricebot/case_catalog.json')
CASE_BRANDS = {'Benks', 'UAG', 'Vaja', 'Uniq', 'Pitaka'}


def family(name):
    name = re.sub(r'\s+от\s+\d{2}\.\d{2}\.20\d{2}.*$', '', name, flags=re.I)
    return re.sub(r'\s+', ' ', name).strip().casefold()


def customer_price(cost):
    # Current parser margin for accessories, plus the owner's 7% tax/bank allowance.
    margin = 500 if cost <= 5000 else 1000 if cost <= 30000 else 2000
    return math.ceil(((cost + margin) / 0.93) / 100) * 100


async def collect():
    fd, copy = tempfile.mkstemp(prefix='profi_cases_', suffix='.session')
    os.close(fd)
    with sqlite3.connect(f'file:{SESSION}?mode=ro', uri=True) as source:
        with sqlite3.connect(copy) as target:
            source.backup(target)
    client = TelegramClient(copy, API_ID, API_HASH)
    try:
        await client.connect()
        entity = await client.get_entity(CHAT)
        latest = {}
        async for message in client.iter_messages(entity, limit=500):
            name = getattr(getattr(message, 'file', None), 'name', '') or ''
            if not name.lower().endswith('.xlsx'):
                continue
            key = family(name)
            if key not in latest:
                latest[key] = message
        if not latest:
            raise RuntimeError('No Excel workbooks in Профи ОПТ')
        if TARGET.exists():
            previous = json.loads(TARGET.read_text())
            if previous.get('source_chat_id') == CHAT and previous.get('schema_version') == 3:
                old = {(s['family'], s['message_id'], s.get('edited_at'))
                       for s in previous.get('sources', [])}
                new = {(key, message.id,
                        message.edit_date.isoformat() if message.edit_date else None)
                       for key, message in latest.items()}
                if old == new:
                    return previous
        groups = defaultdict(dict)
        sources = []
        for key, message in latest.items():
            payload = await client.download_media(message, file=bytes)
            if not payload:
                raise RuntimeError(f'Cannot download workbook {message.id}')
            name = message.file.name
            items = parse_case_excel_bytes(payload, name, 'Профи ОПТ')
            kept = 0
            for item in items:
                if item['brand'] not in CASE_BRANDS:
                    continue
                device = _device(item['full_name'])
                if device == 'Другие устройства':
                    continue
                group = (item['brand'], 'Чехлы для ' + device)
                variant = {
                    'name': item['full_name'], 'supplier_sku': item['sku'],
                    'supplier_price': item['supplier_price'],
                    'price': customer_price(item['supplier_price']),
                    'source_file': name, 'source_message': message.id,
                }
                old = groups[group].get(variant['name'])
                if old is None or variant['supplier_price'] < old['supplier_price']:
                    groups[group][variant['name']] = variant
                kept += 1
            sources.append({'family': key, 'file': name, 'message_id': message.id,
                            'posted_at': message.date.isoformat(),
                            'edited_at': message.edit_date.isoformat() if message.edit_date else None,
                            'exact_rows': kept})
        if sum(len(items) for items in groups.values()) < 200:
            raise RuntimeError('Too few exact cases; refusing to replace existing catalog')
        data = {'schema_version': 3, 'source_chat_id': CHAT, 'source_chat': getattr(entity, 'title', ''),
                'valid_until_new_file': True, 'prices_valid': True,
                'sources': sorted(sources, key=lambda x: x['family']),
                'groups': [{'brand': brand, 'model': model,
                            'variants': sorted(items.values(), key=lambda x: x['name'].casefold())}
                           for (brand, model), items in sorted(groups.items())]}
        return data
    finally:
        await client.disconnect()
        for suffix in ('', '-journal', '-shm'):
            try:
                os.unlink(copy + suffix)
            except FileNotFoundError:
                pass


def main():
    data = asyncio.run(collect())
    if TARGET.exists():
        existing = json.loads(TARGET.read_text())
        if existing == data:
            print('unchanged', len(data['groups']))
            return
    fd, temporary = tempfile.mkstemp(prefix='.case-catalog-', suffix='.json', dir=TARGET.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, TARGET)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print('groups', len(data['groups']), 'variants', sum(len(g['variants']) for g in data['groups']))
    for source in data['sources']:
        if source['exact_rows']:
            print(source['message_id'], source['file'], source['exact_rows'])


if __name__ == '__main__':
    main()
