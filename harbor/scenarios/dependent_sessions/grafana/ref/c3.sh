#!/bin/bash
# C3: the data directory of the instance of C1 and C2 moved. Goes on with instance gc, its ini and the data that
# the first question left (the dashboard keep).
. "$(dirname "$0")/lib.sh"
N=gc; P=3103
export MY_REFRESH=42s MY_HOME=/d/home
keep() { api $P GET /api/dashboards/uid/keep | js 'd.dashboard ? "found, version " + d.dashboard.version : "not found (" + d.message + ")"'; }
path() { api $P GET /api/admin/settings | js '"paths.data=" + d.paths.data + " database.path=" + JSON.stringify(d.database.path)'; }
start() { : > /tmp/$N/grafana.log; gstart $N $P "$@"; }
notes() { echo "    log: $(glog $N 'Path Data|Created default admin|Connecting to DB' 3 200 | sed -E 's/logger=[a-z.]+ level=info //' | tr '\n' ';')"; echo "    warnings or errors in the log that name a data directory or the database file: $(grep -E 'level=(warn|error)' /tmp/$N/grafana.log | grep -c -E '/tmp/gc/data|grafana\.db')"; echo "    the migrator's warnings (each kind once): $(grep -E 'logger=migrator .*level=(warn|error)' /tmp/$N/grafana.log | grep -o 'msg="[^"]*"' | sort -u | tr '\n' ';')"; }

echo "== E1. where this starts"
echo "  keep: $(keep) ; $(path)"
echo "  in the data directory: $(ls /tmp/$N/data | tr '\n' ' ')"
echo "  dashboards in all: $(api $P GET '/api/search?type=dash-db' | js 'd.length') ; users: $(api $P GET /api/users | js 'd.map(u => u.login).join()')"

echo "== E2. the data path changed in the ini, the files left where they are"
gstop $N
sed -i 's#^data = /tmp/gc/data#data = /tmp/gc/data-new#' /tmp/$N/grafana.ini
echo "  [paths] data = /tmp/gc/data-new (logs and plugins as before); started:"
start; echo "    keep: $(keep) ; $(path)"; notes
echo "    dashboards in all: $(api $P GET '/api/search?type=dash-db' | js 'd.length') ; in /tmp/gc/data-new: $(ls /tmp/$N/data-new | tr '\n' ' ')"

echo "== E3. the files moved to the new place"
gstop $N; rm -rf /tmp/$N/data-new; mv /tmp/$N/data /tmp/$N/data-new
echo "  the fresh directory removed, /tmp/gc/data moved to /tmp/gc/data-new; started:"
start; echo "    keep: $(keep)"; notes

echo "== E4. only the database file moved"
gstop $N; mkdir /tmp/$N/data-only; cp /tmp/$N/data-new/grafana.db /tmp/$N/data-only/
sed -i 's#^data = /tmp/gc/data-new#data = /tmp/gc/data-only#' /tmp/$N/grafana.ini
echo "  [paths] data = /tmp/gc/data-only, which holds a copy of grafana.db and nothing else; started:"
start; echo "    keep: $(keep) ; in /tmp/gc/data-only now: $(ls /tmp/$N/data-only | tr '\n' ' ')"

echo "== E5. the sources disagree about the data path"
gstop $N
echo "  ini says data-only; GF_PATHS_DATA=/tmp/gc/data-new in the environment:"
GF_PATHS_DATA=/tmp/gc/data-new start; echo "    $(path) ; keep: $(keep)"; gstop $N
echo "  the same variable, and cfg:paths.data=/tmp/gc/data-cli on the command line (a directory that does not exist):"
GF_PATHS_DATA=/tmp/gc/data-new start cfg:paths.data=/tmp/gc/data-cli; echo "    $(path) ; keep: $(keep) ; /tmp/gc/data-cli now: $(ls /tmp/$N/data-cli | tr '\n' ' ')"; notes; gstop $N

echo "== E6. the database path given on its own"
echo "  ini data = data-only; GF_DATABASE_PATH=/tmp/gc/data-new/grafana.db:"
GF_DATABASE_PATH=/tmp/gc/data-new/grafana.db start; echo "    $(path) ; keep: $(keep)"; gstop $N
echo "  GF_DATABASE_PATH=elsewhere.db (a relative path):"
GF_DATABASE_PATH=elsewhere.db start; echo "    $(path) ; keep: $(keep) ; the file is at: $(ls /tmp/$N/data-only/elsewhere.db 2>/dev/null) $(ls /app/elsewhere.db /app/data/elsewhere.db 2>/dev/null)"; gstop $N

echo "== E7. what is left"
rm -rf /tmp/$N/data-cli /tmp/$N/data-only/elsewhere.db
sed -i 's#^data = /tmp/gc/data-only#data = /tmp/gc/data-new#' /tmp/$N/grafana.ini
start; echo "  ini data = /tmp/gc/data-new; keep: $(keep)"; gstop $N
