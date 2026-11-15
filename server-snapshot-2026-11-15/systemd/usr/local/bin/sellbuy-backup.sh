#!/bin/bash
# Daily backup of SellBuyBot / Veranda BY: databases, photos, Telegram sessions, code, configs.
# Encrypted, deduplicated restic repository. Off-site copy is enabled by RESTIC_COPY_REPOSITORY.
set -euo pipefail
umask 077
export RESTIC_REPOSITORY=${RESTIC_REPOSITORY:-/var/backups/sellbuy-restic}
export RESTIC_PASSWORD_FILE=${RESTIC_PASSWORD_FILE:-/etc/sellbuy/restic.pass}
export XDG_CACHE_HOME=${XDG_CACHE_HOME:-/var/cache/restic}
STAGE=/var/tmp/sellbuy-backup
TAG=sellbuy
install -d -m 700 "$XDG_CACHE_HOME"

echo "=== $(date -Is) backup start"
rm -rf "$STAGE"
install -d -m 700 "$STAGE/db"

# Consistent SQLite copies: never copy a live database file, always use the online backup API.
python3 - "$STAGE/db" <<'PY'
import pathlib
import sqlite3
import sys

out = pathlib.Path(sys.argv[1])
roots = [pathlib.Path('/root/sellbuybot'), pathlib.Path('/root/pricebot')]
skip = ('/venv/', '/backups/', '/__pycache__/', '/product_photos/')
found = 0
for root in roots:
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.suffix not in ('.db', '.sqlite3'):
            continue
        text = str(path)
        if any(part in text for part in skip):
            continue
        target = out / (text.strip('/').replace('/', '_'))
        with sqlite3.connect(f'file:{text}?mode=ro', uri=True) as source, sqlite3.connect(target) as dest:
            source.backup(dest)
        with sqlite3.connect(target) as check:
            result = check.execute('pragma integrity_check').fetchone()[0]
        if result != 'ok':
            raise SystemExit(f'integrity check failed: {path}: {result}')
        print('sqlite ok:', path, target.stat().st_size)
        found += 1
if not found:
    raise SystemExit('no SQLite databases found: refusing to make an empty backup')
PY

sudo -u postgres pg_dump -Fc sellbuy > "$STAGE/db/sellbuy.pg.dump"
mariadb-dump --single-transaction --skip-lock-tables veranda_wp | gzip -c > "$STAGE/db/veranda_wp.sql.gz"
{
  echo "host: $(hostname)"
  echo "date: $(date -Is)"
  echo "sellbuybot DB: $(du -h "$STAGE"/db/*sellbuybot* 2>/dev/null | cut -f1 | head -1)"
  echo "postgres sellbuy: $(du -h "$STAGE/db/sellbuy.pg.dump" | cut -f1)"
  echo "wordpress veranda_wp: $(du -h "$STAGE/db/veranda_wp.sql.gz" | cut -f1)"
  echo "files:"
  find "$STAGE" -type f -printf '  %P %s\n'
} > "$STAGE/MANIFEST"

restic backup --tag "$TAG" --host "$(hostname)" \
  --exclude='*/venv' --exclude='*/venv-img' --exclude='__pycache__' \
  --exclude='*.bak' --exclude='*.bak-*' --exclude='*.bak2-*' \
  --exclude='*.before_*' --exclude='*.before-*' --exclude='*.pyc' \
  --exclude='/root/sellbuybot/database.db' --exclude='/root/sellbuybot/database.db-wal' \
  --exclude='/root/sellbuybot/database.db-shm' --exclude='/root/sellbuybot/backups' \
  --exclude='/root/pricebot/backups' \
  --exclude='/etc/sellbuy/restic.pass' \
  "$STAGE" \
  /root/sellbuybot /root/pricebot \
  /opt/veranda-api /opt/veranda-shop /opt/veranda-product-scout \
  /opt/sellbuy-go-parser /opt/sellbuy-go-catalog \
  /var/www/veranda-wp/wp-content/uploads /var/www/veranda-wp/wp-content/themes \
  /var/www/veranda-shop-ui \
  /etc/nginx /etc/letsencrypt /etc/systemd/system \
  /etc/sellbuy /etc/veranda-shop /root/veranda-wp-secrets.env

restic forget --tag "$TAG" --keep-daily 14 --keep-weekly 8 --keep-monthly 6 --prune
restic check

if [ -n "${RESTIC_COPY_REPOSITORY:-}" ]; then
  echo "=== copying to off-site repository"
  restic copy --repo2 "$RESTIC_COPY_REPOSITORY" \
    ${RESTIC_COPY_PASSWORD_FILE:+--password-file2 "$RESTIC_COPY_PASSWORD_FILE"} \
    --tag "$TAG"
else
  echo "=== no off-site repository configured (RESTIC_COPY_REPOSITORY is empty)"
fi
echo "=== $(date -Is) backup ok"
