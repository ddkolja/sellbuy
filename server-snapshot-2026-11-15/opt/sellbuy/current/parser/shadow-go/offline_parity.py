"""Build a non-public corpus from existing approved supplier rows.

These rows are already normalized by Python, so this is a regression baseline,
not proof of parity on original Telegram posts. No live source is reprocessed.
"""

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, '/root/sellbuybot')
from parser_engine import parse_pricelist


DB = Path('/root/sellbuybot/database.db')
OUT = Path('/var/lib/sellbuy-go-shadow/offline_parity_input.jsonl')


def main(limit=1000):
    db = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    sources = {name: chat_id for chat_id, name in db.execute(
        "SELECT chat_id, chat_title FROM parser_sources "
        "WHERE is_active=1 AND source_type IN ('new','updated')")}
    rows = db.execute(
        "SELECT id, full_name, supplier_price, supplier, updated_at "
        "FROM parser_items WHERE supplier_price > 0 "
        "ORDER BY updated_at DESC, id DESC LIMIT ?", (limit * 10,))
    count = 0
    with OUT.open('w', encoding='utf-8') as output:
        for row_id, name, price, supplier, updated_at in rows:
            if supplier not in sources or not name or price <= 0:
                continue
            text = f'{name} - {price} ₽'
            python_items = [
                {'name': item.get('product', ''), 'price': int(item.get('price') or 0)}
                for item in parse_pricelist(text)
            ]
            event = {'kind':'text','chat_id':sources[supplier],
                     'message_id':-row_id,'source':supplier,
                     'confirmed_at':updated_at or '', 'text':text,
                     'python_items':python_items}
            output.write(json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n')
            count += 1
            if count >= limit:
                break
    db.close()
    print('offline_rows', count)


if __name__ == '__main__':
    main()
