#!/bin/bash
# sellbuy-guard — проверка служб и очереди парсера, алерты в Telegram.
set -uo pipefail

BOT_TOKEN=$(grep -m1 '^BOT_TOKEN=' /etc/sellbuy/sellbuybot.env | cut -d= -f2-)
CHAT_ID=6335862685
STATE=/var/lib/sellbuy-guard
mkdir -p "$STATE"
NOW=$(date +%s)

send() {
  [ -n "$BOT_TOKEN" ] || return 0
  curl -sS --max-time 15 -X POST "https://api.telegram.org/bot$BOT_TOKEN/sendMessage" \
    --data-urlencode "chat_id=$CHAT_ID" --data-urlencode "text=$1" \
    -o /dev/null || true
}

alarm() { # key message
  local f="$STATE/$1" last=0
  [ -f "$f" ] && last=$(cat "$f")
  if [ $((NOW - last)) -ge 3600 ]; then
    send "$2"
    echo "$NOW" > "$f"
  fi
}

recover() { # key message
  local f="$STATE/$1"
  if [ -f "$f" ]; then
    send "$2"
    rm -f "$f"
  fi
}

if [ "${1:-}" = "--test" ]; then
  send "✅ sellbuy-guard: тестовое уведомление"
  exit 0
fi

for s in sellbuy-parser sellbuy-site sellbuy-api sellbuy-pricebot sellbuybot-go sellbuy-ingest sellbuy-ingest-2; do
  if systemctl is-active --quiet "$s"; then
    recover "svc-$s" "🟢 $s снова работает"
  else
    alarm "svc-$s" "🔴 $s не работает (проверка $(date '+%d.%m %H:%M'))"
  fi
done

if out=$(sudo -u postgres psql -p 5434 -d sellbuy -Atc \
  "select count(*) from ingest.raw_messages where processed_at is null and fetched_at < now() - interval '15 minutes'" 2>&1); then
  if [ "$out" -gt 20 ] 2>/dev/null; then
    alarm "backlog" "🔴 Парсер не разбирает очередь: $out сообщений старше 15 минут"
  else
    recover "backlog" "🟢 Очередь парсера разобрана"
  fi
  recover "db" "🟢 PostgreSQL 19 снова доступна"
else
  alarm "db" "🔴 PostgreSQL 19 недоступна: $(echo "$out" | head -1)"
fi

errs=$(journalctl -u sellbuy-ingest -u sellbuy-ingest-2 -u sellbuy-parser -u sellbuy-site -u sellbuy-api \
  --since "10 min ago" -o cat 2>/dev/null | grep -cE 'SQLSTATE|panic:' || true)
if [ "${errs:-0}" -ge 5 ] 2>/dev/null; then
  alarm "dberr" "🔴 Ошибки БД в журналах служб за 10 минут: $errs"
else
  recover "dberr" "🟢 Ошибки БД в журналах прекратились"
fi

offers=$(sudo -u postgres psql -p 5434 -d sellbuy -Atc \
  "select count(*) from catalog.current_offers" 2>/dev/null || echo 0)
if [ "${offers:-0}" -lt 10 ] 2>/dev/null; then
  alarm "offers" "🔴 В каталоге нет актуальных цен: $offers предложений"
else
  recover "offers" "🟢 Актуальные цены в каталоге снова есть: $offers"
fi
