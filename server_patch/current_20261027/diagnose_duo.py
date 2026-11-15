import sqlite3

con = sqlite3.connect('/root/sellbuybot/database.db')
for table in ('parser_items', 'parser_suspicious_items', 'price_overrides'):
    try:
        cols = [x[1] for x in con.execute(f'PRAGMA table_info({table})')]
        print(table, cols)
        if 'full_name' in cols:
            fields = [c for c in ('full_name', 'brand', 'category', 'supplier_price', 'updated_at', 'reason') if c in cols]
            rows = con.execute(f"SELECT {','.join(fields)} FROM {table} WHERE full_name LIKE '%iPhone Duo%' LIMIT 20").fetchall()
            print(rows)
    except Exception as exc:
        print(type(exc).__name__, str(exc))
