#!/bin/bash
# C3: the SQLite file moved, replaced and overwritten while the server runs. Goes on with instance sc (SQLite, users
# old and two).
. "$(dirname "$0")/lib.sh"
N=sc; SP=2103; HP=8103; DB=/tmp/$N/sftpgo.db
list() { rest $HP GET /api/v1/user | js '[(u["id"], u["username"], "max_sessions %d" % u["max_sessions"]) for u in d] if isinstance(d, list) else d'; }
login() { r=$(sfv $SP $1 $2 <<< 'pwd'); case "$r" in *"Remote working directory"*) echo "accepted" ;; *) echo "refused ($r)" ;; esac; }
add() { rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"$1\", \"password\": \"$1-secret\", \"home_dir\": \"/tmp/$N/homes/$1\", \"permissions\": {\"/\": [\"*\"]}}"; }

echo "== E1. where this starts"
echo "  /api/v1/user: $(list) ; providerstatus: $(rest $HP GET /api/v1/providerstatus)"
echo "  database files: $(ls /tmp/$N/*.db | tr '\n' ' ')"
sstop $N; cp $DB /tmp/$N/backup-copy.db; sqlite3 /tmp/$N/backup-copy.db "update users set max_sessions = 5"; sstart $N
echo "  (a copy made for later, with the server stopped: backup-copy.db, in which every user has max_sessions 5)"

echo "== E2. the file moved away under the running server"
mv $DB /tmp/$N/moved-away.db
echo "  mv sftpgo.db moved-away.db ; files: $(ls /tmp/$N/*.db | xargs -n1 basename | tr '\n' ' ')"
echo "  /api/v1/user: $(list) ; login of old: $(login old old-secret) ; providerstatus: $(rest $HP GET /api/v1/providerstatus)"
echo "  add a user: $(add four)"
echo "  PUT on a user: $(rest $HP PUT /api/v1/user/1 '{"max_sessions": 7}')"
echo "  a file sftpgo.db now: $(ls $DB 2>&1 | cut -c1-70)"

echo "== E3. another file put at the path"
sdb $DB
echo "  a fresh, empty database made at sftpgo.db (a new file). /api/v1/user: $(list) ; login of old: $(login old old-secret)"
echo "  add a user: $(add four | cut -c1-90)"
echo "  in the new file: $(sqlite3 $DB 'select count(*) from users') users ; in moved-away.db: $(sqlite3 /tmp/$N/moved-away.db 'select username from users' | tr '\n' ' ')"
sstop $N; sstart $N
echo "  after a restart: /api/v1/user: $(list) ; login of old: $(login old old-secret)"

echo "== E4. the old file put back by renaming, then a copy written over it in place"
sstop $N; mv /tmp/$N/moved-away.db $DB; sstart $N
echo "  restored with the server stopped: /api/v1/user: $(list)"
cp /tmp/$N/backup-copy.db $DB
echo "  cp backup-copy.db sftpgo.db (onto the file in place, the server running). /api/v1/user: $(list)"
echo "  add a user: $(add five | cut -c1-60) ; /api/v1/user: $(list)"
echo "  providerstatus: $(rest $HP GET /api/v1/providerstatus)"

echo "== E5. what the log has of all this"
echo "  lines of the log that name the database file or say that it cannot be written (each kind once):"
slog $N 'sqlite database handle|readonly' 400 230 | sed -E 's/user ."[a-z]+."/user (name)/' | sort -u | sed 's/^/    /'

echo "== E6. a copy written over the file in place, with the same change counter as the file"
counter() { python3 -c 'import sys; print(int.from_bytes(open(sys.argv[1], "rb").read()[24:28], "big"))' "$1"; }
sstop $N; cp $DB /tmp/$N/same-counter.db; sstart $N
add six > /dev/null
sqlite3 /tmp/$N/same-counter.db "update users set max_sessions = 9"
while [ "$(counter /tmp/$N/same-counter.db)" -lt "$(counter $DB)" ]; do sqlite3 /tmp/$N/same-counter.db "update users set max_sessions = 9"; done
echo "  a copy made with the server stopped, then six added through the API and every max_sessions set to 9 in the copy;"
echo "  the change counter (bytes 24 to 27 of the file) is the same in both: $([ "$(counter /tmp/$N/same-counter.db)" = "$(counter $DB)" ] && echo yes || echo no)"
cp /tmp/$N/same-counter.db $DB
echo "  cp same-counter.db sftpgo.db (in place, the server running). in the file: $(sqlite3 $DB 'select username || " " || max_sessions from users order by id' | tr '\n' ',')"
echo "  /api/v1/user right after: $(list)"
echo "  add seven: $(add seven | cut -c1-60)"
echo "  in the file after that write: $(sqlite3 $DB 'select username || " " || max_sessions from users order by id' | tr '\n' ',')"
sstop $N
