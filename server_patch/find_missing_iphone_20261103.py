"""Read-only comparison of today's exact supplier iPhones to the price sheet."""
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from sheets import SHEET_ID, SHEET_PRICES, _get_client, get_catalog_positions
from variant_catalog import DB_PATH, get_variants, normalize_variant

today = datetime.now(ZoneInfo('Europe/Moscow')).date().isoformat()
models = [model for model in get_catalog_positions()
          if model[0] == 'Телефоны' and model[1] == 'Apple']
source = {}
unmatched = []
with sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True) as db:
    rows = db.execute(
        "SELECT pi.full_name, pi.supplier_price, pi.updated_at, pi.supplier, "
        "ps.is_active, ps.source_type FROM parser_items pi "
        "LEFT JOIN parser_sources ps ON ps.chat_title=pi.supplier "
        "WHERE pi.brand='Apple' AND lower(pi.full_name) LIKE '%iphone%'"
    )
    for raw, cost, stamp, supplier, active, kind in rows:
        try:
            day = datetime.fromisoformat(stamp).astimezone(
                ZoneInfo('Europe/Moscow')).date().isoformat()
        except (ValueError, TypeError):
            continue
        if day != today or not (active and kind in ('new', 'updated') and cost and cost > 0):
            continue
        hits = [variant for cat, brand, model in models
                if (variant := normalize_variant(cat, brand, model, raw))
                and variant in get_variants(cat, brand, model)]
        if len(hits) == 1:
            source.setdefault(hits[0], []).append((raw, cost, stamp, supplier))
        else:
            unmatched.append((raw, cost, supplier, len(hits)))

sheet = _get_client().open_by_key(SHEET_ID).worksheet(SHEET_PRICES).get_all_values()
head = sheet[0]
cols = {name: head.index(name) for name in ('Раздел', 'Бренд', 'Позиция', 'Товар')}
sheet_variants = set()
for row in sheet[1:]:
    if len(row) > max(cols.values()) and row[cols['Раздел']] == 'Телефоны' and row[cols['Бренд']] == 'Apple':
        sheet_variants.add(normalize_variant(
            'Телефоны', 'Apple', row[cols['Позиция']], row[cols['Товар']]))

print(f'source={len(source)} sheet={len(sheet_variants)}')
for variant in sorted(source.keys() - sheet_variants):
    print('MISSING', variant, source[variant])
print('UNMATCHED_ROWS', len(unmatched))
for item in sorted(unmatched):
    print('UNMATCHED', item)
