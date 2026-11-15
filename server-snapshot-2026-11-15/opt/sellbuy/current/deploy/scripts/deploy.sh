#!/bin/bash
# Выкладка из тега git: проверка локально -> архив тега -> сборка релиза на
# сервере -> переключение служб. Запуск с ноутбука, из корня репозитория.
#
#   deploy/scripts/deploy.sh v2026.11.15            # собрать и включить
#   deploy/scripts/deploy.sh v2026.11.15 --no-activate   # только собрать
#
# Ничего не выкладывается, если `make check` красный или в рабочем дереве
# есть незакоммиченные изменения.
set -euo pipefail
TAG=${1:?нужен тег, например v2026.11.15}
MODE=${2:-activate}
HOST=${SELLBUY_HOST:-sniper}
BASE=${SELLBUY_BASE:-/opt/sellbuy}
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT"

if [ -n "$(git status --porcelain)" ]; then
  echo "В рабочем дереве есть незакоммиченные изменения — сначала коммит." >&2
  git status --short >&2
  exit 1
fi

echo "=== проверка ==="
make check

if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
  echo "=== тег $TAG уже есть: $(git rev-parse --short "$TAG^{commit}")"
else
  git tag -a "$TAG" -m "Релиз $TAG"
  echo "=== создан тег $TAG на $(git rev-parse --short HEAD)"
fi
COMMIT=$(git rev-parse --short "$TAG^{commit}")

ARCHIVE=$(mktemp "${TMPDIR:-/tmp}/sellbuy-$TAG.XXXXXX").tar.gz
trap 'rm -f "$ARCHIVE"' EXIT
git archive --format=tar.gz --prefix='' -o "$ARCHIVE" "$TAG"
echo "=== архив: $(du -h "$ARCHIVE" | cut -f1), коммит $COMMIT"

echo "=== сервер $HOST: $BASE"
ssh "$HOST" "sudo -n install -d -m 755 $BASE/releases $BASE/venvs $BASE/build $BASE/bin"
scp -q "$ARCHIVE" "$HOST:/tmp/sellbuy-$TAG.tar.gz"
scp -q deploy/scripts/{_lib,release,activate,rollback,check,stage}.sh "$HOST:/tmp/"
ssh "$HOST" "set -e
  sudo -n install -m 600 /tmp/sellbuy-$TAG.tar.gz $BASE/build/$TAG.tar.gz
  rm -f /tmp/sellbuy-$TAG.tar.gz
  sudo -n install -m 755 /tmp/_lib.sh /tmp/release.sh /tmp/activate.sh /tmp/rollback.sh /tmp/check.sh /tmp/stage.sh $BASE/bin/
  rm -f /tmp/_lib.sh /tmp/release.sh /tmp/activate.sh /tmp/rollback.sh /tmp/check.sh /tmp/stage.sh"

echo "=== сборка релиза"
ssh "$HOST" "sudo -n env SELLBUY_BASE=$BASE SELLBUY_COMMIT=$COMMIT $BASE/bin/release.sh $TAG $BASE/build/$TAG.tar.gz"

if [ "$MODE" = "--no-activate" ] || [ "$MODE" = "no-activate" ]; then
  echo "=== собрано без включения: $BASE/releases/$TAG"
  exit 0
fi

echo "=== включение"
ssh "$HOST" "sudo -n env SELLBUY_BASE=$BASE $BASE/bin/activate.sh $TAG"
echo "=== выложено: $TAG"
