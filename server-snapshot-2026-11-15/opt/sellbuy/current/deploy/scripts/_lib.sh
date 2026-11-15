#!/bin/bash
# Общие функции для выкладки. Не запускается сама по себе.
# shellcheck shell=bash

sellbuy_base() { echo "${SELLBUY_BASE:-/opt/sellbuy}"; }

# Тег текущего релиза (пусто, если релиза ещё нет).
current_tag() {  # $1 BASE
  local link
  link=$(readlink "$1/current" 2>/dev/null || true)
  printf '%s' "${link#releases/}"
}

# Перезапускает службу и ждёт, пока она станет active; при адресе — проверяет HTTP.
wait_healthy() {  # $1 юнит, $2 адрес (пусто | http://… | any:http://…)
  local unit=$1 url=${2:-} i code
  for i in $(seq 1 30); do
    systemctl is-active --quiet "$unit" && break
    sleep 1
  done
  systemctl is-active --quiet "$unit" || { echo "$unit: не запустилась" >&2; return 1; }
  [ -z "$url" ] && return 0
  url=${url#any:}
  for i in $(seq 1 30); do
    code=$(curl -s -o /dev/null -m 3 -w '%{http_code}' "$url" || true)
    if [ -n "$code" ] && [ "$code" != "000" ]; then
      return 0
    fi
    sleep 1
  done
  echo "$unit: не отвечает $url" >&2
  return 1
}

# Код служб отличается между двумя релизами (по отпечаткам из CODE-MANIFEST).
# Нет старого релиза — значит перезапускать всё.
changed_services() {  # $1 каталог старого релиза (может быть пустым), $2 каталог нового
  local old=$1 new=$2 app unit name health old_hash new_hash
  while IFS='|' read -r app unit name health _deps; do
    case ${app:-} in ''|\#*) continue ;; esac
    new_hash=$(awk -v a="$app" '$1 == a { print $2 }' "$new/CODE-MANIFEST" 2>/dev/null || true)
    old_hash=$(awk -v a="$app" '$1 == a { print $2 }' "$old/CODE-MANIFEST" 2>/dev/null || true)
    if [ -z "$old_hash" ] || [ "$old_hash" != "$new_hash" ]; then
      printf '%s|%s|%s|%s\n' "$app" "$unit" "$name" "$health"
    fi
  done < "$new/deploy/services.map"
}

# Юниты служб из релиза ставим только если содержимое отличается.
install_release_units() {  # $1 BASE, $2 каталог релиза
  local base=$1 rel=$2 changed=0 file unit
  install -d -m 755 /etc/systemd/system
  for file in "$rel"/deploy/systemd/release/*.service; do
    [ -e "$file" ] || continue
    unit=$(basename "$file")
    if ! cmp -s "$file" "/etc/systemd/system/$unit"; then
      install -m 644 -o root -g root "$file" "/etc/systemd/system/$unit"
      echo "[units] обновлён $unit" >&2
      changed=1
    fi
  done
  [ "$changed" = 1 ] && systemctl daemon-reload
  return 0
}

# Стабильные ссылки на окружения: службы в юнитах всегда зовут *-current.
point_venvs() {  # $1 BASE, $2 каталог релиза
  local base=$1 rel=$2 sellbuy price
  sellbuy=$(sed -n 's/^sellbuy_venv: //p' "$rel/RELEASE")
  price=$(sed -n 's/^price_venv: //p' "$rel/RELEASE")
  [ -x "$sellbuy/bin/python" ] || { echo "нет окружения $sellbuy" >&2; return 1; }
  [ -x "$price/bin/python" ] || { echo "нет окружения $price" >&2; return 1; }
  ln -sfn "$sellbuy" "$base/venvs/sellbuy-current"
  ln -sfn "$price" "$base/venvs/price-current"
}

# Перезапускает перечисленные службы по одной, начиная с наименее заметных.
restart_services() {  # stdin: строки из changed_services
  local app unit name health _deps failed=0
  while IFS='|' read -r app unit name health _deps; do
    echo "[restart] $name ($unit)"
    systemctl restart "$unit" || { failed=1; break; }
    if ! wait_healthy "$unit" "$health"; then
      failed=1
      journalctl -u "$unit" -n 25 --no-pager -o cat >&2 || true
      break
    fi
  done
  return "$failed"
}
