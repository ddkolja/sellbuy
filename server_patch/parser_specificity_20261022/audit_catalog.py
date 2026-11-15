"""Read-only catalog quality audit against the parser's current acceptance rules."""

from collections import Counter
import sqlite3

from parser_module import _product_base, _quality_verdict


con = sqlite3.connect('file:/root/sellbuybot/database.db?mode=ro', uri=True)
rows = con.execute('SELECT brand, category, full_name, supplier_price FROM parser_items').fetchall()
verdicts = Counter()
reasons = Counter()
generic_clean = []
for brand, category, name, price in rows:
    verdict, reason = _quality_verdict(brand, category, name, price)
    verdicts[verdict] += 1
    if verdict != 'clean':
        reasons[reason] += 1
    elif name.strip().casefold() == _product_base(name, brand).strip().casefold():
        generic_clean.append((brand, category, name))

print('records', len(rows), 'verdicts', verdicts)
print('top reasons', reasons.most_common(20))
print('clean base-only examples', generic_clean[:40])
print('clean base-only count', len(generic_clean), Counter(category for _, category, _ in generic_clean))
for category in ('Наушники', 'Акустика', 'Умные колонки', 'Консоли', 'Фототехника', 'Камеры', 'Дроны', 'Аксессуары'):
    names = sorted({name for _, cat, name in generic_clean if cat == category})
    print(category, len(names), names[:80])
