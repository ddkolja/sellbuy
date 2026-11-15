#!/bin/bash
# Проверка «жив ли»: службы текущего релиза, таймеры, диск.
# Запуск на сервере: check.sh   (код возврата 1, если что-то не живо)
set -uo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_lib.sh"
BASE=$(sellbuy_base)
TAG=$(current_tag "$BASE")
REL="$BASE/releases/${TAG}"

fail=0
echo "релиз: ${TAG:-нет}    previous: $(readlink "$BASE/previous" 2>/dev/null || echo нет)"

if [ -z "$TAG" ] || [ ! -d "$REL" ]; then
  echo "ОШИБКА: current не указывает на собранный релиз" >&2
  exit 1
fi

while IFS='|' read -r app unit name health _deps; do
  case ${app:-} in ''|\#*) continue ;; esac
  if systemctl is-active --quiet "$unit"; then
    line="ok   $name ($unit)"
  else
    line="FAIL $name ($unit): $(systemctl is-active "$unit" 2>&1)"
    fail=1
  fi
  if [ -n "$health" ]; then
    url=${health#any:}
    code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$url" || true)
    line="$line  $url -> ${code:-нет ответа}"
    [ -n "$code" ] && [ "$code" != "000" ] || fail=1
  fi
  echo "$line"
done < "$REL/deploy/services.map"

echo "--- таймеры"
for timer in sellbuy-backup.timer sellbuy-restore-check.timer veranda-catalog-sync.timer sellbuy-catalog-import.timer certbot.timer; do
  printf '%-32s %s %s\n' "$timer" "$(systemctl is-enabled "$timer" 2>/dev/null || echo '?')" "$(systemctl is-active "$timer" 2>/dev/null || true)"
done

echo "--- ресурсы"
df -h / | awk 'NR==2 { printf "диск: %s занято, %s свободно (%s)\n", $3, $4, $5 }'
free -h | awk 'NR==2 { printf "память: занято %s, доступно %s\n", $3, $7 }'

exit "$fail"
