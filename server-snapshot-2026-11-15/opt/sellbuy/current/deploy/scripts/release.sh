#!/bin/bash
# Собирает релиз из архива git-тега и проверяет, что код запускается.
# Запуск на сервере от root: release.sh <тег> <архив.tar.gz>
# Ничего в боевых службах не меняет: только создаёт /opt/sellbuy/releases/<тег>.
set -euo pipefail
BASE=${SELLBUY_BASE:-/opt/sellbuy}
TAG=${1:?нужен тег}
ARCHIVE=${2:?нужен архив}
REL="$BASE/releases/$TAG"
PYTHON=${PYTHON:-python3.14}

# Журнал — только в stderr: stdout занят путями окружений.
log() { echo "[release $TAG] $*" >&2; }

install -d -m 755 "$BASE/releases" "$BASE/venvs" "$BASE/build"

if [ -f "$REL/RELEASE" ]; then
  log "релиз уже собран: $REL"
  exit 0
fi

TMP=$(mktemp -d "$BASE/build/tree.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
tar -xzf "$ARCHIVE" -C "$TMP"

# 0. Чужой архив не должен притвориться нашим релизом.
for must in deploy/services.map deploy/data.map bots/sellbuy/main.py bots/price/bot.py; do
  [ -e "$TMP/$must" ] || { log "в архиве нет $must — это не тот архив"; exit 1; }
done

# 1. Зависимости: своё окружение на каждую контрольную сумму lock-файла.
#    Откат на прошлый релиз автоматически берёт прошлое окружение.
# Правки чужих пакетов (deploy/patches/<пакет>/<файл>) входят в имя
# окружения: поменялась правка — окружение собирается заново.
PATCH_HASH=""
if [ -d "$TMP/deploy/patches" ] && [ -n "$(find "$TMP/deploy/patches" -type f -print -quit)" ]; then
  PATCH_HASH=$(find "$TMP/deploy/patches" -type f -print0 | sort -z \
    | xargs -0 sha256sum | sha256sum | cut -c1-8)
fi

apply_patches() {  # $1 каталог venv
  local target=$1 pkg pkgname file sp
  [ -n "$PATCH_HASH" ] || return 0
  sp=$(ls -d "$target"/lib/python*/site-packages)
  for pkg in "$TMP"/deploy/patches/*/; do
    [ -d "$pkg" ] || continue
    pkgname=$(basename "$pkg")
    if [ ! -d "$sp/$pkgname" ]; then
      log "пакета $pkgname в этом окружении нет — правка не нужна"
      continue
    fi
    for file in "$pkg"*.py; do
      [ -e "$file" ] || continue
      cp -f "$file" "$sp/$pkgname/$(basename "$file")"
      log "правка пакета: $pkgname/$(basename "$file")"
    done
  done
}

venv_for() {  # $1 каталог приложения, $2 lock-файл -> путь к venv в stdout
  local app=$1 lock=$2 name hash target build
  name=${app//\//-}
  hash=$(sha256sum "$TMP/$lock" | cut -c1-12)
  [ -n "$PATCH_HASH" ] && hash="$hash-$PATCH_HASH"
  target="$BASE/venvs/$name-$hash"
  if [ ! -x "$target/bin/python" ]; then
    log "окружение $app: $hash"
    build="$BASE/build/venv-$name-$hash"
    rm -rf "$build"
    "$PYTHON" -m venv "$build"
    "$build/bin/pip" install -q --disable-pip-version-check -r "$TMP/$lock" >&2
    apply_patches "$build"
    mv "$build" "$target"
  fi
  printf '%s' "$target"
}

SELLBUY_VENV=$(venv_for bots/sellbuy bots/sellbuy/requirements.lock.txt)
PRICE_VENV=$(venv_for bots/price bots/price/requirements.lock.txt)

# 2. Go-бинарники собираются из исходников этого тега.
log "сборка Go"
(cd "$TMP/parser/shadow-go" && CGO_ENABLED=0 go build -trimpath -o shadowparser .)
(cd "$TMP/api/catalog-go" && CGO_ENABLED=0 go build -trimpath -o catalogapi .)

# 3. Данные остаются на месте, в релиз попадают ссылки.
#    Ссылка ставится даже если файла ещё нет: SQLite и боты создают свои
#    database.db-wal и sessions/ при первом запуске, и они должны появиться
#    в каталоге данных, а не в релизе. Существующий путь в релизе заменяем.
while IFS='|' read -r app dir items; do
  case ${app:-} in ''|\#*) continue ;; esac
  for item in $items; do
    [ -d "$dir" ] || { log "нет каталога данных $dir — пропускаю $app"; break; }
    rm -rf -- "$TMP/$app/$item"
    ln -s "$dir/$item" "$TMP/$app/$item"
  done
done < "$TMP/deploy/data.map"

# 4. Проверка: синтаксис и импорты того, что будет запущено.
log "проверка импортов"
"$PYTHON" -m compileall -q "$TMP/bots" "$TMP/api/catalog"
(cd "$TMP/bots/sellbuy" && env BOT_TOKEN=x API_HASH=x GEMINI_API_KEY=x \
  "$SELLBUY_VENV/bin/python" -c 'import config, database, dictionaries, parser_engine, parser_module, price_freshness')
(cd "$TMP/bots/price" && env BOT_TOKEN=x GEMINI_API_KEY=x \
  "$PRICE_VENV/bin/python" -c 'import config, variant_catalog, i18n, sheets, catalog_engine, cart')
(cd "$TMP/api/catalog" && env BOT_TOKEN=x GEMINI_API_KEY=x SELLBUY_PRICE_DIR="$TMP/bots/price" \
  "$PRICE_VENV/bin/python" -c 'import catalog_api, slugs, price_sources')

# 5. Отпечаток кода каждой службы: по нему активация решает, что перезапускать.
#    Считается только по обычным файлам — данные (симлинки) и __pycache__ не в счёт.
#    В отпечаток входят и каталоги-зависимости из последнего поля services.map:
#    API и бот импортируют код прайс-бота, и без этого остались бы на старом.
code_hash() {  # $1 каталог службы, $2... каталоги-зависимости
  local dir
  for dir in "$@"; do
    [ -d "$TMP/$dir" ] || continue
    (cd "$TMP/$dir" && find . -type f -not -path './__pycache__/*' -print0 \
      | sort -z | xargs -0 sha256sum)
  done | sha256sum | cut -d' ' -f1
}
: > "$TMP/CODE-MANIFEST"
while IFS='|' read -r app _ _ _ deps; do
  case ${app:-} in ''|\#*) continue ;; esac
  echo "$app $(code_hash "$app" $deps)" >> "$TMP/CODE-MANIFEST"
done < "$TMP/deploy/services.map"

# 6. Паспорт релиза: по нему активация понимает, какие окружения включать.
{
  echo "tag: $TAG"
  echo "built: $(date -Is)"
  echo "commit: ${SELLBUY_COMMIT:-неизвестен}"
  echo "sellbuy_venv: $SELLBUY_VENV"
  echo "price_venv: $PRICE_VENV"
  echo "go: $(go version)"
} > "$TMP/RELEASE"

# Каталог релиза должен читаться службами, которые работают не от root
# (sellbuy-shadow). mktemp -d делает 700 — исправляем перед публикацией.
chmod -R a+rX "$TMP"

mv "$TMP" "$REL"
trap - EXIT
log "готово: $REL"
