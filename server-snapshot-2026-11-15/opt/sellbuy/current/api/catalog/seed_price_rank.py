"""Первый снимок порядка цен.

Каталог показывает дорогое выше дешёвого. Живой прайс действует только
внутри рабочего окна, поэтому порядок берётся из снимка. Дальше снимок
обновляет сам API при каждом чтении цен; этот скрипт нужен один раз —
чтобы порядок заработал, не дожидаясь первого рабочего часа.

Цены отсюда наружу не уходят: файл читает только сортировка.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, '/root/pricebot')

import sheets
from config import COL_BRAND, COL_PRICE, COL_PRODUCT, COL_SECTION
from sheets import COL_POSITION
from variant_catalog import get_variants, variant_key

OUT = Path('/opt/veranda-api/price-rank.json')


def main() -> None:
    data = sheets._get_cached('price_data')
    if data is None:
        client = sheets._get_client()
        data = client.open_by_key(sheets.SHEET_ID).worksheet(sheets.SHEET_PRICES).get_all_values()
    if not data:
        raise SystemExit('прайс пуст')

    header = data[0]
    columns = [sheets._find_col(header, name) for name in
               (COL_SECTION, COL_BRAND, COL_POSITION, COL_PRODUCT, COL_PRICE)]
    if -1 in columns:
        raise SystemExit('в прайсе нет нужных столбцов')

    rank: dict[str, int] = {}
    skipped = 0
    for row in data[1:]:
        if any(col >= len(row) for col in columns):
            continue
        category, brand, model, product = (row[col].strip() for col in columns[:4])
        try:
            price = int(float(row[columns[4]].replace(' ', '').replace(',', '.')))
        except (ValueError, TypeError):
            continue
        if price <= 0:
            continue
        name = sheets.normalize_variant(category, brand, model, product)
        if not name or name not in get_variants(category, brand, model):
            skipped += 1
            continue
        key = variant_key(name)
        if key not in rank or price < rank[key]:
            rank[key] = price

    OUT.write_text(json.dumps(rank), encoding='utf-8')
    print(f'в снимке позиций: {len(rank)} | строк мимо каталога: {skipped}')


if __name__ == '__main__':
    main()
