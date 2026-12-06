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
from sheets import get_catalog_positions, get_variant_price
from variant_catalog import get_variants, variant_key

TARGET = Path('/opt/veranda-shop/private/veranda-catalog.json')
models = []
for category, brand, model in get_catalog_positions():
    variants = get_variants(category, brand, model)
    if not variants:
        continue
    models.append({
        'category': category, 'brand': brand, 'model': model,
        'variants': [
            {'name': name, 'key': variant_key(name),
             'price': get_variant_price(category, brand, model, name)}
            for name in variants
        ],
    })
data = {'generated_at': datetime.now(ZoneInfo('Europe/Moscow')).isoformat(timespec='seconds'),
        'models': models}
TARGET.parent.mkdir(parents=True, exist_ok=True)
os.chmod(TARGET.parent, 0o750)
os.chown(TARGET.parent, 0, 33)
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
