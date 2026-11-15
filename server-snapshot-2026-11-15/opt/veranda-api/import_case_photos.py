"""Перенос скачанных официальных галерей в общий склад фото.

Склад один на всех: сайт, бот и приложение берут фото оттуда.
Ключ — вариант, а не «позиция + цвет»: у одной позиции чехлов
(«Чехлы для iPhone 16 Pro Max») десятки разных моделей, цвет их не различает.
Фото, загруженные вручную в панели, живут в своей таблице и не затираются.
"""
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '/root/pricebot')

from variant_catalog import get_variants, variant_key

MANIFEST = Path('/opt/veranda-shop/official-case-images/manifest.json')
SOURCE_DIR = MANIFEST.parent
STORE_DIR = Path('/root/sellbuybot/product_photos')
DB = Path('/root/sellbuybot/database.db')
CATEGORY = 'Чехлы'


def ensure_table(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS variant_photos (
            variant_key TEXT PRIMARY KEY,
            category    TEXT NOT NULL,
            brand       TEXT NOT NULL,
            position    TEXT NOT NULL,
            variant     TEXT NOT NULL,
            files       TEXT NOT NULL,
            source      TEXT,
            updated_at  TEXT
        )""")
    db.execute('CREATE INDEX IF NOT EXISTS variant_photos_position '
               'ON variant_photos(brand, position)')


def main():
    items = json.loads(MANIFEST.read_text())['items']
    STORE_DIR.mkdir(parents=True, exist_ok=True)

    copied = skipped_existing = unmatched = 0
    rows = []

    for sku, item in items.items():
        variants = get_variants(CATEGORY, item['brand'], item['model'])
        if item['name'] not in variants:
            unmatched += 1
            continue

        files = []
        for image in item['images']:
            name = image['file']
            source = SOURCE_DIR / name
            if not source.is_file():
                continue
            target = STORE_DIR / name
            if target.exists():
                skipped_existing += 1
            else:
                shutil.copy2(source, target)
                target.chmod(0o644)
                copied += 1
            files.append(name)

        if not files:
            continue
        rows.append((variant_key(item['name']), CATEGORY, item['brand'], item['model'],
                     item['name'], json.dumps(files), item.get('source_product_url'),
                     datetime.now().isoformat(timespec='seconds')))

    with sqlite3.connect(DB) as db:
        ensure_table(db)
        db.executemany("""
            INSERT INTO variant_photos
                (variant_key, category, brand, position, variant, files, source, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(variant_key) DO UPDATE SET
                files = excluded.files, source = excluded.source,
                updated_at = excluded.updated_at
        """, rows)
        db.commit()
        total = db.execute('SELECT COUNT(*) FROM variant_photos').fetchone()[0]

    print(f'галерей в манифесте: {len(items)}')
    print(f'перенесено вариантов: {len(rows)} | без совпадения: {unmatched}')
    print(f'файлов скопировано: {copied} | уже было: {skipped_existing}')
    print(f'в складе всего вариантов с фото: {total}')


if __name__ == '__main__':
    main()
