#!/bin/bash
# Проверка, что ежесуточный бэкап действительно читается и восстанавливается.
# Ничего не меняет в боевых данных: разворачивает копию во временный каталог и удаляет её.
# Запуск: sellbuy-restore-drill.sh [snapshot-id]   (по умолчанию latest)
set -euo pipefail
umask 077
export RESTIC_REPOSITORY=${RESTIC_REPOSITORY:-/var/backups/sellbuy-restic}
export RESTIC_PASSWORD_FILE=${RESTIC_PASSWORD_FILE:-/etc/sellbuy/restic.pass}
export XDG_CACHE_HOME=${XDG_CACHE_HOME:-/var/cache/restic}
SNAPSHOT=${1:-latest}
TARGET=/var/tmp/sellbuy-restore-drill
PHOTOS=200

cleanup() { rm -rf "$TARGET"; }
trap cleanup EXIT

echo "=== $(date -Is) проверка восстановления снимка $SNAPSHOT"
rm -rf "$TARGET"
install -d -m 700 "$TARGET"

restic restore "$SNAPSHOT" --target "$TARGET" \
  --include "/var/tmp/sellbuy-backup/db/*" \
  --include "/root/sellbuybot/product_photos" \
  --include "/root/sellbuybot/sellbuy_session.session" \
  --include "/etc/systemd/system/sellbuybot.service" >/dev/null

DB="$TARGET/var/tmp/sellbuy-backup/db"
python3 - "$DB" <<'PY'
import pathlib
import sqlite3
import sys

folder = pathlib.Path(sys.argv[1])
bases = sorted(p for p in folder.iterdir() if p.suffix in ('.db', '.sqlite3'))
if not bases:
    raise SystemExit('в снимке нет ни одной SQLite-базы')
for path in bases:
    with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as connection:
        result = connection.execute('pragma integrity_check').fetchone()[0]
        tables = connection.execute("select count(*) from sqlite_master where type='table'").fetchone()[0]
    if result != 'ok':
        raise SystemExit(f'{path.name}: integrity_check = {result}')
    print(f'  sqlite ok: {path.name} ({path.stat().st_size} байт, таблиц {tables})')
PY

pg_restore --list "$DB/sellbuy.pg.dump" >/dev/null
echo "  postgres ok: $(pg_restore --list "$DB/sellbuy.pg.dump" | grep -c ';') объектов"
gzip -t "$DB/veranda_wp.sql.gz"
echo "  wordpress ok: $(du -h "$DB/veranda_wp.sql.gz" | cut -f1)"

PHOTO_DIR="$TARGET/root/sellbuybot/product_photos"
[ -d "$PHOTO_DIR" ] || { echo "ОШИБКА: в снимке нет каталога product_photos" >&2; exit 1; }
python3 - "$PHOTO_DIR" "$PHOTOS" <<'PY'
import pathlib
import sys

folder = pathlib.Path(sys.argv[1])
limit = int(sys.argv[2])
files = sorted(p for p in folder.rglob('*') if p.is_file())
if not files:
    raise SystemExit('ОШИБКА: в снимке нет фотографий')


def intact(path):
    """Обрезанный файл виден по заголовку и концу: PIL на сервере не установлен."""
    size = path.stat().st_size
    if size < 32:
        return False
    with path.open('rb') as f:
        head = f.read(16)
        f.seek(-16, 2)
        tail = f.read()
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return b'IEND' in tail
    if head.startswith(b'\xff\xd8'):
        return b'\xff\xd9' in tail
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return True
    return False


checked = files[:limit]
bad = [p.name for p in checked if not intact(p)]
print(f'  фото: в снимке {len(files)}, проверено {len(checked)}, битых {len(bad)}')
if bad:
    print('  первые битые:', ', '.join(bad[:5]))
    raise SystemExit('ОШИБКА: битые фотографии в бэкапе')
PY

[ -s "$TARGET/root/sellbuybot/sellbuy_session.session" ] || { echo "ОШИБКА: нет файла сессии" >&2; exit 1; }
echo "  сессия: есть"
[ -s "$TARGET/etc/systemd/system/sellbuybot.service" ] || { echo "ОШИБКА: нет юнита" >&2; exit 1; }
echo "  конфигурация: есть"
echo "=== $(date -Is) восстановление проверено, снимок $SNAPSHOT годен"
