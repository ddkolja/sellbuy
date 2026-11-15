"""Фото техники из WordPress — в общий склад, откуда их берут сайт, бот и приложение.

Снимок техники относится к цвету модели, а не к отдельному SKU: у «iPhone 17 256GB
Black eSIM» и «...Black SIM + eSIM» он один. Поэтому кладём в product_photos
(бренд|позиция|цвет), а не в variant_photos — тогда ручная загрузка из панели
заменит импорт в той же строке, а не окажется перекрыта им.

Чехлы пропускаем: у них свой источник — официальные галереи по точному артикулу
в variant_photos. По цвету туда подставился бы снимок другой модели.

Из готовых размеров WordPress берём ближайший от 800 px: оригиналы до 1.2 МБ,
а карточке столько не нужно — витрина грузит полтораста снимков за раз.
"""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '/opt/veranda-api')
sys.path.insert(0, '/root/pricebot')

from catalog_api import _attributes
from sheets import get_catalog_positions
from variant_catalog import get_variants, variant_key

WP = ['/usr/local/bin/wp', '--allow-root', '--path=/var/www/veranda-wp']
UPLOADS = Path('/var/www/veranda-wp/wp-content/uploads')
STORE_DIR = Path('/root/sellbuybot/product_photos')
DB = Path('/root/sellbuybot/database.db')
SKIP_CATEGORY = 'Чехлы'
WANTED_WIDTH = 800
MAX_BYTES = 12_000_000

SIGNATURES = ((b'\xff\xd8\xff', '.jpg'), (b'\x89PNG\r\n\x1a\n', '.png'))


def extension(payload: bytes) -> str | None:
    for magic, ext in SIGNATURES:
        if payload.startswith(magic):
            return ext
    if payload.startswith(b'RIFF') and payload[8:12] == b'WEBP':
        return '.webp'
    return None


def product_sku(category: str, brand: str, model: str, variant: str) -> str:
    """Тот же артикул, что собирает плагин магазина при выгрузке в WordPress."""
    raw = f'{category}|{brand}|{model}|{variant}'
    return 'VB-' + hashlib.sha256(raw.encode()).hexdigest()[:20]


def wordpress_thumbnails() -> dict:
    """{артикул: путь к оригиналу} — только опубликованные товары с главным фото."""
    query = """
        SELECT sku.meta_value, att.meta_value
        FROM wp_posts p
        JOIN wp_postmeta sku ON sku.post_id = p.ID AND sku.meta_key = '_sku'
        JOIN wp_postmeta th ON th.post_id = p.ID AND th.meta_key = '_thumbnail_id'
        JOIN wp_postmeta att ON att.post_id = th.meta_value
                            AND att.meta_key = '_wp_attached_file'
        WHERE p.post_type = 'product' AND p.post_status = 'publish'
    """
    out = subprocess.run(WP + ['db', 'query', query, '--skip-column-names'],
                         capture_output=True, text=True, check=True).stdout
    found = {}
    for line in out.splitlines():
        parts = line.split('\t')
        if len(parts) == 2 and parts[0].startswith('VB-'):
            found[parts[0]] = parts[1]
    return found


def web_sized(relative: str) -> Path | None:
    """Готовый размер WordPress от 800 px по длинной стороне, иначе оригинал."""
    original = UPLOADS / relative
    if not original.is_file():
        return None
    stem, ext = original.stem, original.suffix
    pattern = re.compile(rf'^{re.escape(stem)}-(\d+)x(\d+){re.escape(ext)}$')
    candidates = []
    for sibling in original.parent.iterdir():
        match = pattern.match(sibling.name)
        if match:
            candidates.append((max(int(match.group(1)), int(match.group(2))), sibling))
    fitting = sorted(x for x in candidates if x[0] >= WANTED_WIDTH)
    return fitting[0][1] if fitting else original


def store(path: Path) -> str | None:
    """Кладём файл под именем-отпечатком: одинаковые снимки не дублируются."""
    payload = path.read_bytes()
    ext = extension(payload)
    if ext is None or not (5000 <= len(payload) <= MAX_BYTES):
        return None
    name = hashlib.sha256(payload).hexdigest()[:24] + ext
    target = STORE_DIR / name
    if not target.exists():
        fd, temporary = tempfile.mkstemp(prefix='.image-', dir=STORE_DIR)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(payload)
            os.chmod(temporary, 0o644)
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return name


def main():
    STORE_DIR.mkdir(parents=True, exist_ok=True)
    thumbnails = wordpress_thumbnails()
    print(f'товаров с фото в WordPress: {len(thumbnails)}')

    # Снимок привязан к цвету позиции, пока у цвета он один. Там, где у вариантов
    # снимки разные — «AirPods 5 ANC Wireless» и «AirPods 5 Charging Case» цветом
    # не различаются вовсе, — общий ключ врёт, и такие варианты пишем поимённо.
    groups: dict = {}
    skipped_cases = missing_photo = 0
    for category, brand, model in get_catalog_positions():
        if category == SKIP_CATEGORY:
            skipped_cases += 1
            continue
        for variant in get_variants(category, brand, model):
            relative = thumbnails.get(product_sku(category, brand, model, variant))
            if not relative:
                missing_photo += 1
                continue
            color = _attributes(variant).get('color') or ''
            group = groups.setdefault((category, brand, model, color), {})
            group.setdefault(relative, []).append(variant)

    by_color, by_variant = [], []
    unusable = 0
    now = datetime.now().isoformat(timespec='seconds')
    cache: dict = {}

    def stored(relative: str) -> str | None:
        if relative not in cache:
            source = web_sized(relative)
            cache[relative] = store(source) if source else None
        return cache[relative]

    for (category, brand, model, color), files in groups.items():
        main_file = sorted(files, key=lambda x: (-len(files[x]), x))[0]
        name = stored(main_file)
        if not name:
            unusable += 1
            continue
        by_color.append((brand, model, color, category, name, now))
        for relative, variants in files.items():
            if relative == main_file:
                continue
            own = stored(relative)
            if not own:
                unusable += 1
                continue
            for variant in variants:
                by_variant.append((variant_key(variant), category, brand, model, variant,
                                   json.dumps([own]), 'wordpress', now))

    with sqlite3.connect(DB) as db:
        db.executemany("""
            INSERT INTO product_photos (brand, position, color, category, filename, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(brand, position, color) DO UPDATE SET
                filename = excluded.filename, category = excluded.category,
                updated_at = excluded.updated_at
        """, by_color)
        db.executemany("""
            INSERT INTO variant_photos
                (variant_key, category, brand, position, variant, files, source, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(variant_key) DO UPDATE SET
                files = excluded.files, source = excluded.source,
                updated_at = excluded.updated_at
            WHERE variant_photos.source = 'wordpress'
        """, by_variant)
        db.commit()
        colors = db.execute('SELECT COUNT(*) FROM product_photos').fetchone()[0]
        exact = db.execute("SELECT COUNT(*) FROM variant_photos "
                           "WHERE source = 'wordpress'").fetchone()[0]

    print(f'позиций чехлов пропущено: {skipped_cases}')
    print(f'вариантов без фото в WordPress: {missing_photo} | файл не подошёл: {unusable}')
    print(f'записано: цветов {len(by_color)}, отдельных вариантов {len(by_variant)}')
    print(f'в складе: цветов с фото {colors}, вариантов из WordPress {exact}')


if __name__ == '__main__':
    main()
