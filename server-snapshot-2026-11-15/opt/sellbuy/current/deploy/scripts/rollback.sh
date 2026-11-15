#!/bin/bash
# Возврат на предыдущий релиз: переключает current -> previous и перезапускает
# только те службы, чей код отличается. Без сборки — секунды.
# Запуск на сервере от root: rollback.sh
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_lib.sh"
BASE=$(sellbuy_base)

CUR_TAG=$(current_tag "$BASE")
PREV_LINK=$(readlink "$BASE/previous" 2>/dev/null || true)
PREV_TAG=${PREV_LINK#releases/}

[ -n "$PREV_TAG" ] || { echo "нет предыдущего релиза — откатываться некуда" >&2; exit 1; }
[ "$PREV_TAG" != "$CUR_TAG" ] || { echo "current и previous совпадают ($CUR_TAG) — откат не нужен" >&2; exit 1; }

REL="$BASE/releases/$PREV_TAG"
OLD=""
[ -n "$CUR_TAG" ] && OLD="$BASE/releases/$CUR_TAG"

[ -f "$REL/RELEASE" ] || { echo "предыдущий релиз $PREV_TAG не собран" >&2; exit 1; }

echo "[rollback] $CUR_TAG -> $PREV_TAG"

point_venvs "$BASE" "$REL"
install_release_units "$BASE" "$REL"

# previous теперь указывает на сломанный релиз: повторный rollback вернёт его
# (полезно, если откат был лишним). current переключаем последним.
ln -sfn "releases/${CUR_TAG:-$PREV_TAG}" "$BASE/previous"
ln -sfn "releases/$PREV_TAG" "$BASE/current"

LIST=$(changed_services "$OLD" "$REL")
if [ -z "$LIST" ]; then
  echo "[rollback] код служб тот же, перезапуск не нужен"
  exit 0
fi

if ! printf '%s\n' "$LIST" | restart_services; then
  echo "[rollback] ОШИБКА: служба не поднялась после отката — нужен человек" >&2
  exit 2
fi

echo "[rollback] готово: работает $PREV_TAG"
