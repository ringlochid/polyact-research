#!/bin/bash
# A2: dumping the users and loading a dump. Goes on with instance sa and the users A1 left (mini 1, anna 2, ben 3,
# cora 5).
. "$(dirname "$0")/lib.sh"
N=sa; SP=2101; HP=8101; H=/tmp/$N/homes
state() { rest $HP GET /api/v1/user | js '[(u["id"], u["username"], "max_sessions %d" % u["max_sessions"], "used files %d" % u["used_quota_files"]) for u in d] if isinstance(d, list) else d'; }
can() { r=$(sfv $SP $1 $2 <<< 'pwd'); case "$r" in *"Remote working directory"*) echo yes ;; *) echo "no ($r)" ;; esac; }

echo "== E1. a dump"
echo "  state: $(state)"
echo "  GET /api/v1/dumpdata?output_file=d1.json: $(rest $HP GET '/api/v1/dumpdata?output_file=d1.json')"
echo "  the file: $(ls /tmp/$N/backups | tr '\n' ' ') (in /tmp/sa/backups)"
echo "  what is in it: $(js '"%d users; fields of one: %s" % (len(d["users"]), ", ".join(sorted(d["users"][1].keys())))' < /tmp/$N/backups/d1.json)"
echo "  anna's password in it starts with: $(js '[u["password"] for u in d["users"] if u["username"] == "anna"][0][:30]' < /tmp/$N/backups/d1.json) ; her used_quota_files in it: $(js '[u["used_quota_files"] for u in d["users"] if u["username"] == "anna"][0]' < /tmp/$N/backups/d1.json)"
echo "  output_file=/tmp/sa/elsewhere.json: $(rest $HP GET '/api/v1/dumpdata?output_file=/tmp/sa/elsewhere.json')"
echo "  output_file=../up.json: $(rest $HP GET '/api/v1/dumpdata?output_file=../up.json') ; made: $(ls /tmp/$N/up.json 2>/dev/null)"
echo "  loaddata input_file=d1.json: $(rest $HP GET '/api/v1/loaddata?input_file=d1.json')"

echo "== E2. work goes on after the dump"
rest $HP PUT /api/v1/user/3 '{"max_sessions": 9}' > /dev/null
rest $HP PUT /api/v1/user/2 '{"password": "anna-new"}' > /dev/null
printf 'put /tmp/%s/blob3 second.bin\n' $N | sf $SP anna anna-new > /dev/null
rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"dan\", \"password\": \"dan-secret\", \"home_dir\": \"$H/dan\", \"permissions\": {\"/\": [\"*\"]}}" > /dev/null
rest $HP DELETE /api/v1/user/1 > /dev/null
echo "  ben: max_sessions 9; anna: a new password and one more upload; dan: added; mini: deleted"
echo "  state: $(state)"
echo "  anna logs in with the old password: $(can anna anna-secret) ; with the new one: $(can anna anna-new)"

echo "== E3. the dump loaded"
echo "  GET /api/v1/loaddata?input_file=/tmp/sa/backups/d1.json: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json")"
echo "  state: $(state)"
echo "  anna logs in with the old password: $(can anna anna-secret) ; with the new one: $(can anna anna-new)"
echo "  anna's files on disk: $(ls $H/anna | tr '\n' ' ')"

echo "== E4. scan_quota"
echo "  loaddata with scan_quota=1: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json&scan_quota=1")"; sleep 1.5
echo "  state: $(state)"
echo "  loaddata with scan_quota=2: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json&scan_quota=2")"; sleep 1.5
echo "  state: $(state)"

echo "== E5. a file that is not what the load expects"
echo 'this is not json' > /tmp/$N/backups/bad1.json
echo "  not JSON: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/bad1.json")"
echo "  a file that does not exist: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/none.json")"
echo "{\"users\": [{\"status\": 1, \"username\": \"eve\", \"password\": \"eve-secret\", \"home_dir\": \"$H/eve\", \"permissions\": {\"/\": [\"*\"]}}, {\"username\": \"faulty\"}, {\"status\": 1, \"username\": \"gil\", \"password\": \"gil-secret\", \"home_dir\": \"$H/gil\", \"permissions\": {\"/\": [\"*\"]}}]}" > /tmp/$N/backups/mixed.json
echo "  a dump of three users, the second without the fields a user needs (eve, faulty, gil): $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/mixed.json")"
echo "  users afterwards: $(users $HP)"

echo "== E6. the backups directory read-only between backups"
chmod 555 /tmp/$N/backups
echo "  the directory: $(owners /tmp/$N/backups) ; the server runs as: $(stat -c %U /proc/$(spid $N))"
echo "  GET /api/v1/dumpdata?output_file=d2.json: $(rest $HP GET '/api/v1/dumpdata?output_file=d2.json')"
echo "  the file: $(owners /tmp/$N/backups/d2.json) ; users in it: $(js 'len(d["users"])' < /tmp/$N/backups/d2.json)"

echo "== E7. an sqlite3 shell holding a transaction on the database"
# The shell reads its statements from a pipe that this script keeps open, so that the transaction stays open.
hold() { rm -f /tmp/$N/shell.fifo; mkfifo /tmp/$N/shell.fifo; ( sqlite3 /tmp/$N/sftpgo.db < /tmp/$N/shell.fifo > /tmp/$N/shell.out 2>&1 & ); exec 3> /tmp/$N/shell.fifo; echo "$1" >&3; sleep 0.5; }
release() { echo "COMMIT;" >&3; echo ".quit" >&3; exec 3>&-; sleep 0.5; }
timed() { local s=$(date +%s%N) r; r=$("$@"); echo "$r [after about $(( ($(date +%s%N) - s + 500000000) / 1000000000 )) s]"; }
hold "BEGIN EXCLUSIVE;"
echo " -- the shell: BEGIN EXCLUSIVE;"
echo "  GET /api/v1/dumpdata?output_file=locked.json: $(timed rest $HP GET '/api/v1/dumpdata?output_file=locked.json')"
echo "  the file: $(owners /tmp/$N/backups/locked.json) ; content: $(cat /tmp/$N/backups/locked.json)"
release
echo "  the same dump after the shell ended its transaction: $(rest $HP GET '/api/v1/dumpdata?output_file=unlocked.json') ; users in it: $(js 'len(d["users"])' < /tmp/$N/backups/unlocked.json)"
hold "BEGIN; SELECT count(*) FROM users;"
echo " -- the shell: BEGIN; SELECT count(*) FROM users;"
echo "  GET /api/v1/dumpdata?output_file=shared.json: $(timed rest $HP GET '/api/v1/dumpdata?output_file=shared.json') ; users in it: $(js 'len(d["users"])' < /tmp/$N/backups/shared.json)"
echo "  GET /api/v1/loaddata?input_file=/tmp/sa/backups/d1.json: $(timed rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json")"
release
echo "  the server log: $(grep -c 'database is locked' /tmp/$N/sftpgo.log) lines with 'database is locked'"
echo "  users: $(users $HP)"

echo "== E8. what is left for the next questions"
echo "  users: $(users $HP) ; the dump: /tmp/sa/backups/d1.json"
