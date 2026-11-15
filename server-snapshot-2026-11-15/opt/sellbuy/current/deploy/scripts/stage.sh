#!/bin/bash
# Стенд: каталог API текущего релиза на отдельном порту, с копией базы.
# Боевые службы и боевые данные не затрагиваются.
#
#   stage.sh                 # текущий релиз, порт 9602 (оставить работать)
#   stage.sh v2026.11.15     # конкретный собранный релиз
#   stage.sh stop            # остановить
#
# Telegram-часть на стенде не работает: токен подставной, к Telegram стенд
# не подключается. Заявки не отправляются — журнал и база у копии свои.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_lib.sh"
BASE=$(sellbuy_base)
UNIT=sellbuy-stage-api
STAGE=${SELLBUY_STAGE_DIR:-/opt/sellbuy/stage}
PORT=${SELLBUY_STAGE_PORT:-9602}

ARG=${1:-start}
if [ "$ARG" = "stop" ]; then
  systemctl stop "$UNIT" 2>/dev/null || true
  echo "стенд остановлен"
  exit 0
fi

if [ -f "$BASE/releases/$ARG/RELEASE" ]; then
  TAG=$ARG
else
  TAG=$(current_tag "$BASE")
  [ -n "$TAG" ] || TAG=$(ls -1 "$BASE/releases" 2>/dev/null | sort | tail -1)
fi
REL="$BASE/releases/$TAG"
[ -d "$REL" ] || { echo "нет собранного релиза" >&2; exit 1; }

PRICE_VENV=$(sed -n 's/^price_venv: //p' "$REL/RELEASE")
[ -x "$PRICE_VENV/bin/python" ] || PRICE_VENV="$BASE/venvs/price-current"
[ -x "$PRICE_VENV/bin/python" ] || { echo "нет окружения прайс-бота" >&2; exit 1; }

install -d -m 755 "$STAGE" "$STAGE/data"

# Копия боевой базы — через online backup, не копированием живого файла.
if [ -f /root/sellbuybot/database.db ]; then
  python3 - <<PY
import sqlite3
source = sqlite3.connect('file:/root/sellbuybot/database.db?mode=ro', uri=True)
target = sqlite3.connect('$STAGE/data/sellbuy.db')
source.backup(target)
target.close(); source.close()
PY
  echo "база: копия в $STAGE/data/sellbuy.db ($(du -h "$STAGE/data/sellbuy.db" | cut -f1))"
else
  echo "нет боевой базы — стенд поднимется без фото товаров" >&2
fi

systemctl stop "$UNIT" 2>/dev/null || true
systemd-run --unit="$UNIT" --collect --service-type=simple \
  --working-directory="$REL/api/catalog" \
  --setenv=BOT_TOKEN=stage \
  --setenv=GEMINI_API_KEY=stage \
  --setenv=SELLBUY_PRICE_DIR="$REL/bots/price" \
  --setenv=VERANDA_API_PORT="$PORT" \
  --setenv=VERANDA_API_JOURNAL="$STAGE/data/orders.sqlite3" \
  --setenv=SELLBUY_PHOTO_DB="$STAGE/data/sellbuy.db" \
  "$PRICE_VENV/bin/python" catalog_api.py >/dev/null

if wait_healthy "$UNIT" "http://127.0.0.1:$PORT/api/v1/health"; then
  echo "стенд: http://127.0.0.1:$PORT/  (релиз $TAG, журнал в $STAGE/data)"
else
  journalctl -u "$UNIT" -n 20 --no-pager -o cat >&2 || true
  exit 1
fi
