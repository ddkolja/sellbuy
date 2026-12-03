"""Где цену дал только один поставщик.

Если предложение единственное, сравнивать не с чем — значит есть смысл
поискать этот товар в других чатах. Отчёт читает панель.
"""
import json
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, '/root/pricebot')

import sheets
from config import COL_BRAND, COL_PRICE, COL_PRODUCT, COL_SECTION
from sheets import COL_POSITION, get_catalog_positions
from variant_catalog import DB_PATH, normalize_variant

OUT = Path('/opt/veranda-api/price-sources.json')


def main() -> None:
    data = sheets._get_cached('price_data')
    if data is None:
        client = sheets._get_client()
        data = client.open_by_key(sheets.SHEET_ID).worksheet(sheets.SHEET_PRICES).get_all_values()
    header = data[0]
    cols = [sheets._find_col(header, n) for n in
            (COL_SECTION, COL_BRAND, COL_POSITION, COL_PRODUCT, COL_PRICE, 'Поставщик')]
    approved = set(get_catalog_positions())

    # The exported sheet contains the selected price, not every supplier offer.
    # It defines which exact variants are currently shown to customers.
    displayed = {}
    for row in data[1:]:
        if any(c >= len(row) for c in cols):
            continue
        category, brand, model, product = (row[c].strip() for c in cols[:4])
        if (category, brand, model) not in approved:
            continue
        try:
            price = int(float(row[cols[4]].replace(' ', '').replace(',', '.')))
        except (ValueError, TypeError):
            continue
        if price <= 0:
            continue
        name = normalize_variant(category, brand, model, product)
        if not name:
            continue
        key = (category, brand, model, name)
        displayed[key] = price

    # Count independent, authorised supplier quotes from this trading day.
    # Otherwise almost every row is incorrectly labelled "one supplier".
    moscow = datetime.now(ZoneInfo('Europe/Moscow'))
    day_start = moscow.replace(hour=9, minute=0, second=0, microsecond=0)
    if moscow < day_start:
        day_start -= timedelta(days=1)
    cutoff = day_start.astimezone(ZoneInfo('UTC')).isoformat(timespec='seconds')
    positions_by_brand = defaultdict(list)
    for category, brand, model in approved:
        positions_by_brand[brand].append((category, model))
    offers = defaultdict(dict)  # exact variant -> independent supplier prices
    with sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=30) as db:
        rows = db.execute(
            'SELECT pi.supplier, pi.brand, pi.full_name, pi.supplier_price '
            'FROM parser_items AS pi JOIN parser_sources AS ps '
            'ON ps.chat_title = pi.supplier '
            "WHERE ps.is_active = 1 AND ps.source_type IN ('new', 'updated') "
            'AND pi.updated_at >= ? AND pi.supplier_price > 0', (cutoff,))
        for supplier, brand, raw, price in rows:
            for category, model in positions_by_brand.get(brand, ()):
                name = normalize_variant(category, brand, model, raw)
                key = (category, brand, model, name)
                if not name or key not in displayed:
                    continue
                old = offers[key].get(supplier)
                if old is None or price < old:
                    offers[key][supplier] = price
                break

    single, several = [], 0
    for (category, brand, model, name), displayed_price in displayed.items():
        by_supplier = offers.get((category, brand, model, name), {})
        if len(by_supplier) == 1:
            supplier = next(iter(by_supplier))
            single.append({'category': category, 'brand': brand, 'position': model,
                           'variant': name, 'supplier': supplier, 'price': displayed_price})
        elif len(by_supplier) > 1:
            several += 1

    single.sort(key=lambda x: (-x['price'], x['position']))
    OUT.write_text(json.dumps({
        'at': datetime.now().isoformat(timespec='seconds'),
        'single': single, 'single_total': len(single), 'several_total': several,
        'unmatched_total': len(displayed) - len(single) - several,
        'price_day_from': day_start.isoformat(timespec='seconds'),
    }, ensure_ascii=False, indent=1), encoding='utf-8')

    by_supplier = defaultdict(int)
    for row in single:
        by_supplier[row['supplier']] += 1
    print(f'комплектаций с ценой: {len(displayed)}')
    print(f'предложение единственное: {len(single)} | есть с чем сравнить: {several} | источник не сопоставлен: {len(displayed) - len(single) - several}')
    for supplier, count in sorted(by_supplier.items(), key=lambda x: -x[1])[:10]:
        print(f'   {supplier[:34]:<36} {count}')


if __name__ == '__main__':
    main()
