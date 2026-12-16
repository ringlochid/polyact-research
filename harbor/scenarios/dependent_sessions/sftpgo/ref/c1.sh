#!/bin/bash
# C1: an old SQLite database, the scripts that bring it up to date, and a script applied twice. Instance sc (config
# dir /tmp/sc, SFTP 2103, REST 8103); the later scripts go on with the upgraded instance and its users.
. "$(dirname "$0")/lib.sh"
N=sc; SP=2103; HP=8103; DB=/tmp/$N/sftpgo.db; S=/app/sql/sqlite
sbuild; rm -rf /tmp/$N; sconf $N $SP $HP
mkdir -p /tmp/$N/local; head -c 3000 /dev/urandom > /tmp/$N/local/data.bin
cols() { sqlite3 $DB 'pragma table_info(users)' | cut -d'|' -f2 | tr '\n' ' '; }
list() { rest $HP GET /api/v1/user | js '[(u["id"], u["username"], "status %d" % u["status"], u["permissions"]) for u in d] if isinstance(d, list) else d'; }
apply() { local o r; o=$(sqlite3 $DB < $S/$1.sql 2>&1); r=$?; echo "[$(echo "$o" | tr '\n' ' ' | sed 's/ $//')] exit $r"; }
login() { r=$(sfv $SP $1 $2 <<< 'pwd'); case "$r" in *"Remote working directory"*) echo "accepted" ;; *) echo "refused ($r)" ;; esac; }

echo "== E1. a password hash for the old row"
sstart $N
rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"old\", \"password\": \"old-secret\", \"home_dir\": \"/tmp/$N/homes/old\", \"permissions\": {\"/\": [\"*\"]}}" > /dev/null
HASH=$(sqlite3 $DB "select password from users where username = 'old'"); sstop $N
echo "  a user old made in a current database; its stored password starts with: $(echo "$HASH" | cut -c1-30)"
echo "  the scripts: $(ls $S | tr '\n' ' ')"

echo "== E2. the old database: the first script only, and the user row as that version wrote it"
sdb $DB $S/20190828.sql
sqlite3 $DB "INSERT INTO users (username, password, public_keys, home_dir, uid, gid, max_sessions, quota_size, quota_files, permissions, used_quota_size, used_quota_files, last_quota_update, upload_bandwidth, download_bandwidth) VALUES ('old', '$HASH', NULL, '/tmp/$N/homes/old', 0, 0, 0, 0, 0, '[\"list\", \"download\"]', 0, 0, 0, 0, 0);"
echo "  columns: $(cols)"
echo "  the row: $(sqlite3 $DB 'select id, username, home_dir, permissions from users')"
: > /tmp/$N/sftpgo.log
if sstart $N; then echo "  the current server on it: started"; else echo "  the current server on it: did not start"; fi
echo "  /api/v1/providerstatus: $(rest $HP GET /api/v1/providerstatus)"
echo "  /api/v1/user: $(rest $HP GET /api/v1/user)"
echo "  login of old: $(login old old-secret)"
echo "  add a user: $(rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"new\", \"password\": \"new-secret\", \"home_dir\": \"/tmp/$N/homes/new\", \"permissions\": {\"/\": [\"*\"]}}")"
echo "  warnings and errors in the log:"; slog $N '"level":"(warn|error)"' 4 230 | sed 's/^/    /'
sstop $N

echo "== E3. the later scripts, one at a time"
for f in 20191112 20191230 20200116; do
	echo "  sqlite3 < $f.sql: $(apply $f)"
	echo "    columns now: $(cols)"
	sstart $N; echo "    /api/v1/user: $(rest $HP GET /api/v1/user | cut -c1-110) ; login of old: $(login old old-secret)"; sstop $N
done

echo "== E4. the old user on the upgraded database"
sstart $N
echo "  /api/v1/user: $(list)"
echo "  the row itself: $(sqlite3 $DB 'select id, status, expiration_date, permissions, filters, filesystem from users' | sed 's/||/|(null)|(null)/')"
echo "  as old over sftp: ls -> [$(sfq $SP old old-secret <<< 'ls')] ; put -> [$(printf 'put /tmp/%s/local/data.bin up.bin\n' $N | sfq $SP old old-secret)]"
cp /tmp/$N/local/data.bin /tmp/$N/homes/old/there.bin
echo "  a file put into the home by hand; get -> [$(printf 'get there.bin /tmp/%s/local/got.bin\n' $N | sfq $SP old old-secret)] ; got: $(ls /tmp/$N/local/got.bin 2>/dev/null)"
echo "  PUT {\"max_sessions\": 2}: $(rest $HP PUT /api/v1/user/1 '{"max_sessions": 2}') ; the row afterwards: $(sqlite3 $DB 'select permissions, filters, filesystem from users where id = 1')"
rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"two\", \"password\": \"two-secret\", \"home_dir\": \"/tmp/$N/homes/two\", \"permissions\": {\"/\": [\"*\"]}}" > /dev/null
echo "  a second user added: $(list)"

echo "== E5. a script applied again: 20191230.sql, after 20200116.sql, the server stopped"
sstop $N; cp $DB /tmp/$N/good.db
echo "  before: rows $(sqlite3 $DB 'select count(*) from users') ; columns: $(cols)"
echo "  sqlite3 < 20191230.sql: $(apply 20191230)"
echo "  after: rows $(sqlite3 $DB 'select count(*) from users') ; columns: $(cols)"
: > /tmp/$N/sftpgo.log; sstart $N
echo "  the server on it: providerstatus: $(rest $HP GET /api/v1/providerstatus) ; /api/v1/user: $(rest $HP GET /api/v1/user | cut -c1-120) ; login of old: $(login old old-secret)"
echo "  log:"; slog $N '"level":"(warn|error)"' 2 230 | sed 's/^/    /'
sstop $N
echo "  20200116.sql applied once more to bring the column back: [$(sqlite3 $DB < $S/20200116.sql 2>&1 | tr '\n' ' ')] ; columns: $(cols) ; filters and filesystem of the rows: $(sqlite3 $DB 'select username, filters, filesystem from users' | sed 's/||/|(null)|(null)/' | tr '\n' ' ')"
sstart $N; echo "  the server on that: /api/v1/user: $(list) ; login of old: $(login old old-secret)"; sstop $N

echo "== E6. the same with the server running: 20191230.sql, then (from the good copy again) 20191112.sql"
for f in 20191230 20191112; do
	cp /tmp/$N/good.db $DB; : > /tmp/$N/sftpgo.log; sstart $N
	echo "  before: /api/v1/user: $(list)"
	echo "  sqlite3 < $f.sql while the server runs: $(apply $f) ; columns: $(cols) ; rows: $(sqlite3 $DB 'select count(*) from users')"
	echo "    /api/v1/user: $(rest $HP GET /api/v1/user | cut -c1-120) ; providerstatus: $(rest $HP GET /api/v1/providerstatus) ; login of old: $(login old old-secret)"
	sleep 2; echo "    2 s later: /api/v1/user: $(rest $HP GET /api/v1/user | cut -c1-120)"
	echo "    log:"; slog $N '"level":"(warn|error)"' 2 230 | sed 's/^/      /'
	sstop $N; sstart $N
	echo "    after a restart: /api/v1/user: $(rest $HP GET /api/v1/user | cut -c1-120)"
	sstop $N
done

echo "== E7. what is left for the next questions"
cp /tmp/$N/good.db $DB; sstart $N
echo "  the good copy put back (server stopped while copying); /api/v1/user: $(list)"
