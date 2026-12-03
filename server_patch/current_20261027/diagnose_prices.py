from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

import sheets
from variant_catalog import get_variants, normalize_variant

ws = sheets._get_client().open_by_key(sheets.SHEET_ID).worksheet(sheets.SHEET_PRICES)
data = ws.get_all_values()
now = datetime.now(ZoneInfo('Europe/Moscow'))
print('now', now.isoformat(timespec='seconds'), 'rows', len(data) - 1)
print('headers', data[0])
cols = {name: sheets._find_col(data[0], name) for name in ('Раздел', 'Бренд', 'Позиция', 'Товар', 'Дата цены', 'Цена клиенту')}
print('columns', cols)
for model in ('iPhone 16', 'iPhone 17', 'iPhone 17 Pro', 'iPhone 17 Pro Max', 'iPhone 18 Pro', 'iPhone 18 Pro Max', 'iPhone Duo'):
    rows = [r for r in data[1:] if len(r) > cols['Товар'] and model.casefold() in r[cols['Товар']].casefold()]
    positions = Counter(r[cols['Позиция']] for r in rows)
    matched = []
    for row in rows:
        if row[cols['Позиция']] != model:
            continue
        variant = normalize_variant('Телефоны', 'Apple', model, row[cols['Товар']])
        if variant not in get_variants('Телефоны', 'Apple', model):
            continue
        try:
            stamp = datetime.fromisoformat(row[cols['Дата цены']]).astimezone(now.tzinfo)
        except (ValueError, TypeError):
            continue
        age = (now - stamp).total_seconds()
        if stamp.date() == now.date() and 10 <= stamp.hour < 19 and 0 <= age <= 4 * 3600:
            matched.append((variant, row[cols['Цена клиенту']]))
    print(model, 'raw', len(rows), 'positions', positions, 'fresh_exact', len(matched), 'examples', matched[:4])
