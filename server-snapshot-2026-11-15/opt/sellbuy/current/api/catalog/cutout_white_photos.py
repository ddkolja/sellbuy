"""Убрать белую подложку у фотографий каталога.

Витрина кладёт фото на светлую панель. Снимок на белом прямоугольнике виден
как заплатка, а прозрачный ложится ровно. Срезается только тот фон, что связан
с краем кадра: белое внутри товара (корпус, ремешок, коробка) остаётся на месте.

Запуск без аргументов — разбор без изменений. С --apply переписывает каталог.
Исходные файлы не удаляются, карта замен пишется рядом.
"""
import json
import sqlite3
import sys
from collections import deque
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from PIL import Image

STORE = Path('/root/sellbuybot/product_photos')
DB = Path('/root/sellbuybot/database.db')
REPORT = Path('/opt/veranda-api/cutout-report.json')
TOLERANCE = 12  # насколько тёмным ещё считать фон белым


def used_files(db) -> set:
    names = set()
    for (name,) in db.execute('SELECT filename FROM product_photos'):
        if name:
            names.add(name)
    for (files,) in db.execute('SELECT files FROM variant_photos'):
        try:
            names.update(json.loads(files))
        except (TypeError, ValueError):
            continue
    return names


def on_white(image: Image.Image) -> bool:
    """Фон белый по всему периметру — значит это студийный снимок на бумаге."""
    width, height = image.size
    pixels = image.load()
    step_x, step_y = max(1, width // 60), max(1, height // 60)
    border = [pixels[x, y] for x in range(0, width, step_x) for y in (0, height - 1)]
    border += [pixels[x, y] for y in range(0, height, step_y) for x in (0, width - 1)]
    light = sum(1 for c in border if c[3] >= 8 and min(c[:3]) >= 255 - TOLERANCE)
    return light / len(border) > 0.97


def cut(image: Image.Image) -> Image.Image:
    width, height = image.size
    pixels = image.load()
    seen = bytearray(width * height)
    queue = deque()
    for x in range(width):
        queue.append((x, 0))
        queue.append((x, height - 1))
    for y in range(height):
        queue.append((0, y))
        queue.append((width - 1, y))
    while queue:
        x, y = queue.popleft()
        offset = y * width + x
        if seen[offset]:
            continue
        seen[offset] = 1
        colour = pixels[x, y]
        if colour[3] >= 8 and min(colour[:3]) < 255 - TOLERANCE:
            continue
        pixels[x, y] = (255, 255, 255, 0)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < width and 0 <= ny < height and not seen[ny * width + nx]:
                queue.append((nx, ny))
    box = image.getchannel('A').getbbox()
    return image.crop(box) if box else image


def main() -> None:
    apply = '--apply' in sys.argv
    with sqlite3.connect(DB) as db:
        names = sorted(used_files(db))
    renames, skipped, failed, untouched = {}, 0, 0, 0

    for name in names:
        source = STORE / name
        if not source.is_file():
            failed += 1
            continue
        try:
            image = Image.open(source).convert('RGBA')
        except Exception:
            failed += 1
            continue
        if not on_white(image):
            untouched += 1
            continue
        if not apply:
            skipped += 1
            continue
        try:
            trimmed = cut(image)
            # Белый товар на белом фоне заливка съедает вместе с подложкой.
            # Если от кадра почти ничего не осталось, фото лучше не трогать.
            # getcolors отдаёт пары (сколько пикселей, значение), именно в таком порядке.
            opaque = sum(count for count, value in (trimmed.getchannel('A').getcolors(1 << 16) or [])
                         if value > 8)
            if (trimmed.width < 40 or trimmed.height < 40
                    or opaque < 0.02 * image.width * image.height):
                failed += 1
                continue
            raw_path = STORE / 'tmp-cutout.png'
            trimmed.save(raw_path, 'PNG', optimize=True)
            raw = raw_path.read_bytes()
            raw_path.unlink()
            new_name = sha256(raw).hexdigest()[:24] + '.png'
            target = STORE / new_name
            if not target.exists():
                target.write_bytes(raw)
                target.chmod(0o644)
            renames[name] = new_name
        except Exception as error:
            print(f'{name}: {error}')
            failed += 1

    if not apply:
        print(f'всего фото: {len(names)} | на белом фоне: {skipped} | '
              f'уже в порядке: {untouched} | не прочиталось: {failed}')
        return

    now = datetime.now().isoformat(timespec='seconds')
    changed_product = changed_variant = 0
    with sqlite3.connect(DB) as db:
        for (row_id, name) in db.execute('SELECT id, filename FROM product_photos').fetchall():
            if name in renames:
                db.execute('UPDATE product_photos SET filename=?, updated_at=? WHERE id=?',
                           (renames[name], now, row_id))
                changed_product += 1
        for (key, files) in db.execute('SELECT variant_key, files FROM variant_photos').fetchall():
            try:
                items = json.loads(files)
            except (TypeError, ValueError):
                continue
            swapped = [renames.get(x, x) for x in items]
            if swapped != items:
                db.execute('UPDATE variant_photos SET files=?, updated_at=? WHERE variant_key=?',
                           (json.dumps(swapped), now, key))
                changed_variant += 1
        db.commit()

    REPORT.write_text(json.dumps({'at': now, 'renames': renames}, indent=1), encoding='utf-8')
    print(f'переделано файлов: {len(renames)} | строк product_photos: {changed_product} | '
          f'строк variant_photos: {changed_variant} | не вышло: {failed}')
    print(f'карта замен: {REPORT} (старые файлы на месте, откат возможен)')


if __name__ == '__main__':
    main()
