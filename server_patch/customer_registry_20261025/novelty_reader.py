"""Read-only model discovery from supplier quotes for owner review."""

import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

DB_PATH = Path('/root/sellbuybot/database.db')
IPHONE = re.compile(r'\biphone\s*(?:1[4-8](?:\s*(?:pro\s*max|pro|plus|e))?|air|duo)\b', re.I)
WATCH = (
    ('Google Pixel 11 Pro Fold', 'Google', r'\bGoogle Pixel 11 Pro Fold\b',
     'https://blog.google/products-and-platforms/devices/pixel/new-pixel-devices-2026/',
     'Уточнить SIM и точную конфигурацию у поставщика'),
    ('Google Pixel 11 Pro XL', 'Google', r'\bGoogle Pixel 11 Pro XL\b',
     'https://blog.google/products-and-platforms/devices/pixel/new-pixel-devices-2026/',
     'Уточнить SIM и точную конфигурацию у поставщика'),
    ('Google Pixel 11 Pro', 'Google', r'\bGoogle Pixel 11 Pro\b',
     'https://blog.google/products-and-platforms/devices/pixel/new-pixel-devices-2026/',
     'Уточнить SIM и точную конфигурацию у поставщика'),
    ('Google Pixel 11', 'Google', r'\bGoogle Pixel 11\b',
     'https://blog.google/products-and-platforms/devices/pixel/new-pixel-devices-2026/',
     'Уточнить SIM и точную конфигурацию у поставщика'),
    ('DJI Mic Mini 2S', 'DJI', r'\bDJI Mic Mini 2S\b',
     'https://store.dji.com/au/product/dji-mic-mini-2s-tx-rx', ''),
    ('DJI Osmo 360 II', 'DJI', r'\b(?:DJI )?Osmo 360 II\b',
     'https://store.dji.com/ca/product/osmo-360-2', ''),
    ('GoPro MISSION 1 PRO ILS', 'GoPro', r'\bGoPro Mission 1 Pro\b',
     'https://gopro.com/en/us/news', 'Нужно подтвердить точный комплект'),
)


def read_iphone_candidates(catalog: list, db_path: Path = DB_PATH) -> dict:
    known = {model.casefold(): model for cat, brand, model in catalog
             if cat == 'Телефоны' and brand == 'Apple'}
    found = defaultdict(lambda: {'quotes': 0, 'suppliers': set(), 'latest': ''})
    if db_path.is_file():
        with closing(sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=5)) as conn:
            for name, supplier, updated_at in conn.execute("""
                SELECT COALESCE(NULLIF(product,''), full_name), supplier, updated_at
                FROM parser_items WHERE category='Телефоны' AND brand='Apple'
            """):
                match = IPHONE.search(name or '')
                if not match:
                    continue
                model = re.sub(r'^iphone', 'iPhone', re.sub(r'\s+', ' ', match.group()), flags=re.I)
                model = re.sub(r'\bpro\b', 'Pro', model, flags=re.I)
                model = re.sub(r'\bmax\b', 'Max', model, flags=re.I)
                model = re.sub(r'\bduo\b', 'Duo', model, flags=re.I)
                model = re.sub(r'\bair\b', 'Air', model, flags=re.I)
                item = found[model]
                item['quotes'] += 1
                if supplier:
                    item['suppliers'].add(supplier)
                item['latest'] = max(item['latest'], updated_at or '')
    rows = []
    for model, item in found.items():
        rows.append({'model': model, 'in_catalog': model.casefold() in known,
                     'quotes': item['quotes'], 'suppliers': len(item['suppliers']),
                     'latest': item['latest']})
    rows.sort(key=lambda x: (x['in_catalog'], -x['suppliers'], x['model']))
    watch_patterns = [(model, brand, re.compile(pattern, re.I), url, note)
                      for model, brand, pattern, url, note in WATCH]
    watch_found = {model: {'quotes': 0, 'suppliers': set(), 'latest': ''}
                   for model, *_ in WATCH}
    if db_path.is_file():
        with closing(sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=5)) as conn:
            for name, supplier, updated_at in conn.execute("""
                SELECT COALESCE(NULLIF(product,''), full_name), supplier, updated_at
                FROM parser_items WHERE brand IN ('Google','DJI','GoPro')
            """):
                for model, brand, pattern, _, _ in watch_patterns:
                    if pattern.search(name or ''):
                        item = watch_found[model]
                        item['quotes'] += 1
                        if supplier:
                            item['suppliers'].add(supplier)
                        item['latest'] = max(item['latest'], updated_at or '')
                        break
    all_known = {model.casefold() for _, _, model in catalog}
    watchlist = [
        {'model': model, 'brand': brand, 'in_catalog': model.casefold() in all_known,
         'quotes': watch_found[model]['quotes'],
         'suppliers': len(watch_found[model]['suppliers']),
         'latest': watch_found[model]['latest'], 'source': url, 'note': note}
        for model, brand, _, url, note in WATCH
    ]
    watchlist.sort(key=lambda row: (row['in_catalog'], -row['suppliers'], row['model']))
    return {'catalog_models': list(known.values()), 'candidates': rows,
            'watchlist': watchlist}
