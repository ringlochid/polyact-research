#!/bin/bash
# A3: a user changed while it has a session open. Goes on with instance sa, its users and the dump d1.json.
. "$(dirname "$0")/lib.sh"
N=sa; SP=2101; HP=8101; H=/tmp/$N/homes
ID=$(rest $HP GET '/api/v1/user?username=anna' | js 'd[0]["id"]')
conns() { rest $HP GET /api/v1/connection | js '[(c["username"], c["protocol"], "transfers %d" % len(c.get("active_transfers") or [])) for c in d]'; }
# An sftp session that stays open: commands are written to descriptor 9, what it prints goes to session.out.
rm -f /tmp/$N/in; mkfifo /tmp/$N/in
( sshpass -p anna-secret sftp -q -P $SP -o BatchMode=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o HostKeyAlgorithms=+ssh-rsa -o PreferredAuthentications=password anna@127.0.0.1 < /tmp/$N/in > /tmp/$N/session.out 2>&1 & )
exec 9> /tmp/$N/in
say() { : > /tmp/$N/session.out; echo "$1" >&9; sleep 1.2; tr '\r' '\n' < /tmp/$N/session.out | grep -v -E '^sftp>|^[[:space:]]*$|blob3|100%' | sed 's/[[:space:]]*$//' | tr -s '\n' ';' | sed 's/;$//'; }

echo "== E1. a session of anna, opened before any change"
echo "  anna: $(user $HP $ID)"
echo "  the session: pwd -> [$(say pwd)] ; ls -> [$(say ls)]"
echo "  /api/v1/connection: $(conns)"
echo "  fields of a connection: $(rest $HP GET /api/v1/connection | js 'sorted(d[0].keys())')"

echo "== E2. home_dir, uid and gid changed while the session is open"
echo "  PUT {\"home_dir\": \"$H/anna-moved\", \"uid\": 1777, \"gid\": 1888}: $(rest $HP PUT /api/v1/user/$ID "{\"home_dir\": \"$H/anna-moved\", \"uid\": 1777, \"gid\": 1888}")"
echo "  anna now: $(user $HP $ID)"
echo "  the open session: put during.bin -> [$(say "put /tmp/$N/blob3 during.bin")] ; ls -> [$(say ls)]"
echo "  on disk: $(owners $H/anna/during.bin $H/anna-moved $H/anna-moved/during.bin)"
echo "  /api/v1/connection: $(conns)"

echo "== E3. a new login of anna, the first session still open"
echo "  new login: ls -> [$(sfq $SP anna anna-secret <<< 'ls')] ; put fresh.bin -> [$(printf 'put /tmp/%s/blob3 fresh.bin\n' $N | sfq $SP anna anna-secret)]"
echo "  on disk: $(owners $H/anna-moved $H/anna-moved/fresh.bin)"
echo "  old home: $(ls $H/anna | tr '\n' ' ')"
echo "  the open session after that: put later.bin -> [$(say "put /tmp/$N/blob3 later.bin")]"
echo "  on disk: $(owners $H/anna/later.bin $H/anna-moved/later.bin)"

echo "== E4. the dump of the previous question loaded while the session is open"
echo "  loaddata d1.json: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json")"
echo "  anna now: $(user $HP $ID)"
echo "  the open session: put afterload.bin -> [$(say "put /tmp/$N/blob3 afterload.bin")] ; on disk: $(owners $H/anna/afterload.bin)"
echo "  PUT again to the moved values, then the open session once more:"
rest $HP PUT /api/v1/user/$ID "{\"home_dir\": \"$H/anna-moved\", \"uid\": 1777, \"gid\": 1888}" > /dev/null
echo "    put again.bin -> [$(say "put /tmp/$N/blob3 again.bin")] ; on disk: $(owners $H/anna/again.bin $H/anna-moved/again.bin)"

echo "== E5. the session ended"
echo "bye" >&9; exec 9>&-; sleep 1
echo "  /api/v1/connection: $(conns)"
echo "  anna logs in again: ls -> [$(sfq $SP anna anna-secret <<< 'ls')]"

echo "== E6. what is left"
rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json" > /dev/null
echo "  the dump loaded once more, so that anna is as at the dump: $(user $HP $ID)"
echo "  homes: $(ls $H | tr '\n' ' ') ; in anna's: $(ls $H/anna | tr '\n' ' ')"
rm -f /tmp/$N/in
