#!/bin/bash
set -eu
cd "$(dirname "$0")"/..
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
dir=$(mktemp -d /tmp/veranda.XXXXXX)
initdb -A trust -D "$dir/db" --locale=C -E UTF8 >/dev/null
pg_ctl -D "$dir/db" -o "-c listen_addresses='' -k $dir" -l "$dir/log" -w start
trap 'pg_ctl -D "$dir/db" -m fast stop' EXIT
unset PGSERVICE PGSERVICEFILE PGHOSTADDR PGPORT PGUSER PGOPTIONS
export PGHOST=$dir PGDATABASE=postgres
unset DATABASE_URL
[[ "$(psql -XAt -c 'SHOW data_directory')" == "$dir/db" || "$(psql -XAt -c 'SHOW data_directory')" == "/private$dir/db" ]] || exit 1
psql -X -v ON_ERROR_STOP=1 -f pond/preview.pgsql
psql -X -v ON_ERROR_STOP=1 -f schema.sql
POND_PREVIEW=$dir go test -timeout 0 -count=1 -v -run '^TestPreview$'
