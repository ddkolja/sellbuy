"""Карантин разбора: что поставщики прислали, а каталог не принял.

Строка может не дойти до каталога по двум причинам: либо позиция у нас не
заведена, либо название написано так, что разобрать его нельзя. Разделять это
важно — первое решается заведением позиции, второе правкой разбора.
"""
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, '/root/pricebot')

from sheets import get_catalog_positions
from variant_catalog import DB_PATH, normalize_variant

DAYS = 21
# Строки, которые товаром не являются: реклама, контакты, объявления.
NOT_A_PRODUCT = re.compile(r'(?i)(@\w|\+7\s*\d|куплю|продам\s+оптом|подписыва|канал|чат\b|'
                           r'доставка|склад\b|прайс\b|актуальн|наличие\s*$)')


def main() -> None:
    positions = get_catalog_positions()
    by_brand = defaultdict(list)
    for category, brand, model in positions:
        by_brand[brand].append((category, model))
    known_models = {(b, m) for _, b, m in positions}

    con = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=30)
    rows = list(con.execute(
        'SELECT pi.supplier, pi.brand, pi.full_name, pi.updated_at '
        'FROM parser_items AS pi JOIN parser_sources AS ps '
        'ON ps.chat_title = pi.supplier '
        "WHERE ps.is_active = 1 AND ps.source_type IN ('new', 'updated') "
        f'AND pi.updated_at >= date("now", "-{DAYS} days")'))
    con.close()

    kept = []
    parsed = 0
    for supplier, brand, raw, seen in rows:
        if not raw or NOT_A_PRODUCT.search(raw):
            continue
        hit = False
        for category, model in by_brand.get(brand, []):
            if normalize_variant(category, brand, model, raw):
                hit = True
                break
        if hit:
            parsed += 1
            continue
        # Позиция у нас есть, но название не поддалось — это дефект разбора.
        head = raw.casefold().lstrip('[] ')
        near = False
        for b, m in known_models:
            if b != brand:
                continue
            short = m
            for prefix in ('Apple ', 'Galaxy '):
                if m.startswith(prefix):
                    short = m[len(prefix):]
            if head.startswith(m.casefold()) or head.startswith(short.casefold()):
                near = True
                break
        kept.append((supplier or '—', brand or '—', raw[:160],
                     'название не разобралось' if near else 'позиция не заведена',
                     seen))

    with sqlite3.connect('/root/sellbuybot/database.db', timeout=30) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS parse_quarantine (
                supplier TEXT, brand TEXT, raw TEXT, reason TEXT, seen_at TEXT,
                PRIMARY KEY (brand, raw)
            )""")
        db.execute('DELETE FROM parse_quarantine')
        db.executemany('INSERT OR REPLACE INTO parse_quarantine '
                       '(supplier, brand, raw, reason, seen_at) VALUES (?,?,?,?,?)', kept)
        db.commit()

    counts = defaultdict(int)
    for _, _, _, reason, _ in kept:
        counts[reason] += 1
    print(f'строк за {DAYS} дней: {len(rows)} | разобрано: {parsed} | в карантине: {len(kept)}')
    for reason, count in counts.items():
        print(f'   {reason}: {count}')


if __name__ == '__main__':
    main()
