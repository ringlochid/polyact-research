#!/bin/bash
# C2: the instance of C1 moved to the bolt provider (and the memory provider), users carried over with a dump. Goes
# on with instance sc (SQLite, users old and two).
. "$(dirname "$0")/lib.sh"
N=sc; SP=2103; HP=8103; J=/tmp/$N/sftpgo.json
list() { rest $HP GET /api/v1/user | js '[(u["id"], u["username"], "status %d" % u["status"], "max_sessions %d" % u["max_sessions"]) for u in d] if isinstance(d, list) else d'; }
login() { r=$(sfv $SP $1 $2 <<< 'pwd'); case "$r" in *"Remote working directory"*) echo "accepted" ;; *) echo "refused ($r)" ;; esac; }
provider() { sed -i -E "s/\"driver\": \"[a-z]+\"/\"driver\": \"$1\"/; s/\"name\": \"[a-z.]+\"/\"name\": \"$2\"/" $J; }
add() { rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"$1\", \"password\": \"$1-secret\", \"home_dir\": \"/tmp/$N/homes/$1\", \"permissions\": {\"/\": [\"*\"]}}"; }
# Starts the server in the foreground for some seconds and reports how it ended.
try() { ( cd /tmp/$N; : > sftpgo.log; timeout $1 $B serve --config-dir /tmp/$N > try.out 2>&1; c=$?; [ $c = 124 ] && echo "still running after $1 s (stopped by the script)" || echo "ended by itself, exit status $c" ); }

echo "== E1. where this starts (SQLite)"
echo "  /api/v1/user: $(list)"
echo "  a username that exists: $(add old)"
echo "  dump: $(rest $HP GET '/api/v1/dumpdata?output_file=sqlite.json') -> $(ls /tmp/$N/backups | tr '\n' ' ')"
sstop $N

echo "== E2. bolt"
provider bolt sftpgo.bolt
echo "  \"driver\": \"bolt\", \"name\": \"sftpgo.bolt\"; no such file yet: $(ls /tmp/$N/sftpgo.bolt 2>&1 | cut -c1-60)"
sstart $N && echo "  started; the file now: $(ls /tmp/$N/sftpgo.bolt) ; providerstatus: $(rest $HP GET /api/v1/providerstatus)"
echo "  /api/v1/user: $(list) ; login of old: $(login old old-secret)"
echo "  loaddata of the SQLite dump: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/sqlite.json")"
echo "  /api/v1/user: $(list) ; login of old: $(login old old-secret)"
echo "  a username that exists: $(add old)"
echo "  delete id 2, then add a new user: $(rest $HP DELETE /api/v1/user/2 | cut -c1-60) ; new id: $(add three | js 'd.get("id", d)') ; /api/v1/user: $(list)"
echo "  loaddata of the same dump again: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/sqlite.json" | cut -c1-70) ; /api/v1/user: $(list)"
sstop $N

echo "== E3. the configuration names the wrong file"
provider bolt sftpgo.db
echo "  bolt on the SQLite file: $(try 6)"
echo "    log: $(slog $N '"level":"(warn|error)"' 1 220)"
echo "    REST port: $(curl -s -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:$HP/api/v1/version) (000: nothing listens)"
provider sqlite sftpgo.bolt
( cd /tmp/$N; : > sftpgo.log; setsid nohup $B serve --config-dir /tmp/$N > try.out 2>&1 < /dev/null & ); sleep 4
echo "  SQLite on the bolt file, 4 s after the start: process $([ -n "$(spid $N)" ] && echo running || echo gone) ; REST port: $(curl -s -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:$HP/api/v1/version) ; SFTP port open: $(nc -z 127.0.0.1 $SP && echo yes || echo no)"
echo "    providerstatus: $(rest $HP GET /api/v1/providerstatus) ; /metrics: $(curl -s -m 5 http://127.0.0.1:$HP/metrics | grep '^sftpgo_dataprovider_availability')"
echo "    /api/v1/user: $(rest $HP GET /api/v1/user) ; login of old: $(login old old-secret)"
echo "    log: $(slog $N '"level":"(warn|error)"' 2 200 | tr '\n' ' ')"
sstop $N

echo "== E4. memory"
provider memory sftpgo.db; sstart $N
echo "  started; /api/v1/user: $(list)"
echo "  loaddata of the dump: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/sqlite.json" | cut -c1-70) ; /api/v1/user: $(list) ; login of old: $(login old old-secret)"
sstop $N; sstart $N
echo "  after a restart: /api/v1/user: $(list)"
sstop $N

echo "== E5. back on SQLite for the next question"
provider sqlite sftpgo.db; sstart $N
echo "  /api/v1/user: $(list)"
