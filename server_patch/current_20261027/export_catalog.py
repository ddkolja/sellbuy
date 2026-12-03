"""Export exactly the customer price bot's curated models, SKUs and fresh prices.

Run with the pricebot virtual environment; never derive prices from parser_items here.
"""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, '/root/pricebot')
from sheets import (SHEET_ID, SHEET_PRICES, _find_col, _fresh_price_rows,
                    _get_client, get_catalog_positions)
from variant_catalog import get_variants, normalize_variant, variant_key

TARGET = Path('/var/www/veranda-wp/wp-content/uploads/veranda-catalog.json')
raw = _get_client().open_by_key(SHEET_ID).worksheet(SHEET_PRICES).get_all_values()
# The public Telegram bot has a strict opening window. The storefront may show
# a quote after closing only while it remains from today and <4 hours old.
fresh = _fresh_price_rows(raw, require_customer_window=False)
prices = {}
if fresh:
    cols = [_find_col(fresh[0], title) for title in
            ('Раздел', 'Бренд', 'Позиция', 'Товар', 'Входная цена', 'Наша цена')]
    if -1 in cols:
        raise ValueError('Price sheet is missing required columns')
    for row in fresh[1:]:
        if any(i >= len(row) for i in cols):
            continue
        category, brand, model, product, cost_text, quoted = (row[i].strip() for i in cols)
        variant = normalize_variant(category, brand, model, product)
        if variant is None:
            continue
        try:
            cost = int(float(cost_text.replace(' ', '').replace(',', '.')))
            quote = int(float(quoted.replace(' ', '').replace(',', '.')))
        except ValueError:
            continue
        if cost <= 0 or quote <= cost:
            continue
        # Store pricing includes the agreed 6% tax and 1% bank commission.
        # iPhone must also earn at least 6,000 RUB before those charges.
        base = max(quote, cost + 6000) if brand == 'Apple' and model.startswith('iPhone') else quote
        quote = ((base + 92) // 93) * 100
        key = (category, brand, model, variant)
        prices[key] = min(prices.get(key, quote), quote)

models = []
for category, brand, model in get_catalog_positions():
    variants = get_variants(category, brand, model)
    if not variants:
        continue
    models.append({
        'category': category, 'brand': brand, 'model': model,
        'variants': [
            {'name': name, 'key': variant_key(name),
             'price': prices.get((category, brand, model, name))}
            for name in variants
        ],
    })
data = {'generated_at': datetime.now(ZoneInfo('Europe/Moscow')).isoformat(timespec='seconds'),
        'models': models}
TARGET.parent.mkdir(parents=True, exist_ok=True)
fd, temporary = tempfile.mkstemp(prefix='.veranda-catalog-', suffix='.json', dir=TARGET.parent)
try:
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, separators=(',', ':'))
        stream.flush(); os.fsync(stream.fileno())
    os.chmod(temporary, 0o640)
    os.chown(temporary, 0, 33)
    os.replace(temporary, TARGET)
finally:
    if os.path.exists(temporary): os.unlink(temporary)
print('models=%d variants=%d priced=%d' % (len(models), sum(len(m['variants']) for m in models),
      sum(v['price'] is not None for m in models for v in m['variants'])))
