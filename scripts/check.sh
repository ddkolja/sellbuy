#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

for module in go go-api go-ingest go-migrate go-parser go-pricebot go-site; do
  if [[ ! -f "$repo_dir/$module/go.mod" ]]; then
    continue
  fi
  printf '\n== %s ==\n' "$module"
  (cd "$repo_dir/$module" && go test ./... && go vet ./...)
done

printf '\n== python syntax ==\n'
find "$repo_dir" -maxdepth 1 -name '*.py' -print0 | xargs -0 python3 -m py_compile

printf '\n== webapp ==\n'
node --check "$repo_dir/webapp/static/app.js"
if [[ -f "$repo_dir/webapp/static/app.login.test.cjs" ]]; then
  node --test "$repo_dir/webapp/static/app.login.test.cjs"
fi

printf '\nAll checks passed.\n'
