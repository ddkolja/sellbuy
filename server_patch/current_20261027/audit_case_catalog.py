import json
import sqlite3
from pathlib import Path

db = sqlite3.connect('file:/root/sellbuybot/database.db?mode=ro', uri=True)
print('SOURCE', list(db.execute('SELECT chat_id, chat_title, source_type, is_active, access_error FROM parser_sources WHERE source_type=?', ('case_excel',))))
for label, sql, arg in [
    ('CASE_NAME', 'full_name LIKE ?', '%чех%'),
    ('CASE_ENGLISH', 'full_name LIKE ?', '%case%'),
    ('ACCESSORIES', 'category=?', 'Аксессуары'),
    ('EXCEL_SOURCE', 'supplier=?', 'П43-45 ТЯК Москва — Excel чехлы'),
]:
    print(label, db.execute(f'SELECT count(*), max(updated_at) FROM parser_items WHERE {sql}', (arg,)).fetchone())
print('SUPPLIERS', list(db.execute('SELECT supplier, count(*), max(updated_at) FROM parser_items WHERE lower(supplier) LIKE ? GROUP BY supplier ORDER BY count(*) DESC LIMIT 20', ('%тяк%',))))
print('CATEGORIES', list(db.execute('SELECT category, count(*) FROM parser_items GROUP BY category ORDER BY count(*) DESC LIMIT 30')))
for row in db.execute('SELECT full_name,category,supplier_price,supplier,updated_at FROM parser_items WHERE category=? ORDER BY updated_at DESC LIMIT 12', ('Аксессуары',)):
    print('ITEM', row)

for path in [Path('/var/www/veranda-wp/wp-content/uploads/veranda-catalog.json')]:
    try:
        catalog = json.loads(path.read_text())
        models = catalog.get('models', [])
        print('SITE_MODELS', len(models), 'CASES', [m.get('model') for m in models if 'чех' in str(m).lower() or 'case' in str(m).lower()][:12])
    except Exception as exc:
        print('SITE_ERROR', repr(exc))

other = Path('/root/pricebot')
if other.exists():
    print('PRICEBOT_FILES', [p.name for p in other.iterdir() if p.suffix in ('.db', '.sqlite', '.json')][:20])
