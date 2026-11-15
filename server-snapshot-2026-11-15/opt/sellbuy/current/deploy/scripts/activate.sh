#!/bin/bash
# Переключает боевые службы на собранный релиз и проверяет их здоровье.
# Запуск на сервере от root: activate.sh <тег>
# Если служба не поднялась — возвращает current на предыдущий релиз.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_lib.sh"
BASE=$(sellbuy_base)
TAG=${1:?нужен тег}
REL="$BASE/releases/$TAG"

[ -f "$REL/RELEASE" ] || { echo "нет собранного релиза $TAG (сначала release.sh)" >&2; exit 1; }

CUR_TAG=$(current_tag "$BASE")
OLD=""
[ -n "$CUR_TAG" ] && OLD="$BASE/releases/$CUR_TAG"

echo "[activate] $TAG (было: ${CUR_TAG:-нет})"

# 1. Окружения и юниты этого релиза.
point_venvs "$BASE" "$REL"
install_release_units "$BASE" "$REL"

# 2. Точки возврата: previous -> то, что работает сейчас.
if [ -n "$CUR_TAG" ] && [ "$CUR_TAG" != "$TAG" ]; then
  ln -sfn "releases/$CUR_TAG" "$BASE/previous"
fi
ln -sfn "releases/$TAG" "$BASE/current"

# 3. Перезапускаем только службы с изменившимся кодом.
LIST=$(changed_services "$OLD" "$REL")
if [ -z "$LIST" ]; then
  echo "[activate] код служб не изменился, перезапуск не нужен"
  exit 0
fi

if ! printf '%s\n' "$LIST" | restart_services; then
  echo "[activate] ОШИБКА: служба не поднялась, откатываюсь на ${CUR_TAG:-предыдущий релиз}" >&2
  "$HERE/rollback.sh" || {
    echo "[activate] ОТКАТ ТОЖЕ НЕ УДАЛСЯ — нужен человек: systemctl status" >&2
    exit 2
  }
  exit 1
fi

echo "[activate] готово: $TAG"
