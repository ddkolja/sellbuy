"""Keep separate current quotes for the same SKU from different suppliers."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


DB = Path('/root/sellbuybot/database.db')
BACKUP_DIR = Path('/opt/veranda-backups')


def main() -> None:
    con = sqlite3.connect(DB, timeout=30)
    con.execute('PRAGMA busy_timeout=30000')
    indexes = con.execute('PRAGMA index_list(parser_items)').fetchall()
    unique_columns = [
        [column[2] for column in con.execute(f'PRAGMA index_info({index[1]})')]
        for index in indexes if index[2]
    ]
    if ['sku', 'flags', 'supplier'] in unique_columns:
        print('Already migrated')
        return
    if ['sku', 'flags'] not in unique_columns:
        raise RuntimeError(f'Unexpected parser_items constraints: {unique_columns}')

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup_path = BACKUP_DIR / f'parser-items-before-supplier-key-{stamp}.sqlite3'
    with sqlite3.connect(backup_path) as backup:
        con.backup(backup)
    before = con.execute('SELECT count(*) FROM parser_items').fetchone()[0]

    con.execute('BEGIN IMMEDIATE')
    try:
        con.execute('''CREATE TABLE parser_items_supplier_key (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT NOT NULL,
            sku_display TEXT DEFAULT '',
            brand TEXT DEFAULT '',
            product TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            category TEXT DEFAULT '',
            flags TEXT DEFAULT '',
            supplier_price INTEGER DEFAULT 0,
            our_price INTEGER DEFAULT 0,
            photo TEXT DEFAULT '',
            supplier TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(sku, flags, supplier)
        )''')
        columns = ('id', 'sku', 'sku_display', 'brand', 'product', 'full_name',
                   'category', 'flags', 'supplier_price', 'our_price', 'photo',
                   'supplier', 'updated_at')
        names = ', '.join(columns)
        con.execute(f'INSERT INTO parser_items_supplier_key ({names}) '
                    f'SELECT {names} FROM parser_items')
        copied = con.execute('SELECT count(*) FROM parser_items_supplier_key').fetchone()[0]
        if copied != before:
            raise RuntimeError(f'Copied {copied} of {before} rows')
        con.execute('DROP TABLE parser_items')
        con.execute('ALTER TABLE parser_items_supplier_key RENAME TO parser_items')
        con.execute('CREATE INDEX parser_items_brand_name ON parser_items(brand, full_name)')
        con.commit()
    except Exception:
        con.rollback()
        raise
    print(f'Migrated {before} rows; backup: {backup_path}')


if __name__ == '__main__':
    main()
