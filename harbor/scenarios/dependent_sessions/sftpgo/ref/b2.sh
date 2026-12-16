#!/bin/bash
# B2: uid, gid and home_dir of users who have files, changed through the API on the first instance (sa, as the
# first three questions left it), and what that means for the files on disk (B1).
. "$(dirname "$0")/lib.sh"
N=sa; SP=2101; HP=8101; H=/tmp/$N/homes
ID=$(rest $HP GET '/api/v1/user?username=anna' | js 'd[0]["id"]')
tree() { ( cd $H && for f in "$@"; do if [ -e "$f" ]; then stat -c '%A %u:%g %n' "$f"; else echo "(not there) $f"; fi; done ) | tr '\n' ';' | sed 's/;$//'; }

echo "== E1. where this starts"
echo "  anna: $(user $HP $ID)"
echo "  on disk (in /tmp/sa/homes): $(tree anna anna/report.bin anna/sub anna/sub/inner.bin)"

echo "== E2. uid and gid changed"
echo "  PUT {\"uid\": 1801, \"gid\": 1901}: $(rest $HP PUT /api/v1/user/$ID '{"uid": 1801, "gid": 1901}')"
echo "  right after: $(tree anna anna/report.bin anna/sub)"
echo "  anna logs in and uploads: [$(printf 'put /tmp/%s/blob3 after-uid.bin\nput /tmp/%s/blob3 sub/after-uid.bin\nput /tmp/%s/blob3 report.bin\n' $N $N $N | sfq $SP anna anna-secret)]"
echo "  after: $(tree anna anna/report.bin anna/after-uid.bin anna/sub anna/sub/inner.bin anna/sub/after-uid.bin)"

echo "== E3. home_dir changed"
echo "  PUT {\"home_dir\": \"$H/anna-vol2\"}: $(rest $HP PUT /api/v1/user/$ID "{\"home_dir\": \"$H/anna-vol2\"}")"
echo "  right after: $(tree anna-vol2)"
echo "  anna logs in: ls -> [$(sfq $SP anna anna-secret <<< 'ls')]"
echo "  new place: $(tree anna-vol2) ; files in it: $(ls $H/anna-vol2 | wc -l)"
echo "  old place: $(ls $H/anna | tr '\n' ' ')"

echo "== E4. the files moved by hand to a third place, then home_dir pointed at it"
mv $H/anna $H/anna-vol3
echo "  mv /tmp/sa/homes/anna /tmp/sa/homes/anna-vol3 (as root); PUT home_dir: $(rest $HP PUT /api/v1/user/$ID "{\"home_dir\": \"$H/anna-vol3\"}")"
echo "  anna logs in: ls -> [$(sfq $SP anna anna-secret <<< 'ls')] ; put: [$(printf 'put /tmp/%s/blob3 after-move.bin\n' $N | sfq $SP anna anna-secret)]"
echo "  on disk: $(tree anna-vol3 anna-vol3/report.bin anna-vol3/second.bin anna-vol3/after-move.bin)"

echo "== E4b. a user who stays logged in: one SFTP session kept open while uid, gid and home_dir change, and while the files are moved"
rest $HP POST /api/v1/user "{\"status\": 1, \"username\": \"olga\", \"password\": \"olga-secret\", \"home_dir\": \"$H/olga\", \"uid\": 1505, \"gid\": 1605, \"permissions\": {\"/\": [\"*\"]}}" > /dev/null
OID=$(rest $HP GET '/api/v1/user?username=olga' | js 'd[0]["id"]')
FF=/tmp/$N/olga.fifo; rm -f $FF; mkfifo $FF
( sshpass -p olga-secret sftp -P $SP -o BatchMode=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o HostKeyAlgorithms=+ssh-rsa -o LogLevel=ERROR -o PreferredAuthentications=password -b $FF olga@127.0.0.1 > /tmp/$N/olga.out 2>&1 ) &
exec 7> $FF
say() { ( echo "$1" >&7 ) 2> /dev/null; sleep 1.5; }
say "put /tmp/$N/blob3 first.bin"
echo "  olga (a new user, uid 1505, gid 1605) logged in, one session kept open, and uploaded first.bin: $(tree olga olga/first.bin)"
echo "  PUT {\"uid\": 1806, \"gid\": 1906, \"home_dir\": \"$H/olga-vol2\"}: $(rest $HP PUT /api/v1/user/$OID "{\"uid\": 1806, \"gid\": 1906, \"home_dir\": \"$H/olga-vol2\"}")"
say "put /tmp/$N/blob3 after-change.bin"
echo "  put after-change.bin in the open session; on disk: $(tree olga olga/after-change.bin olga-vol2)"
mv $H/olga $H/olga-vol3
echo "  mv olga olga-vol3 (as root); PUT home_dir olga-vol3: $(rest $HP PUT /api/v1/user/$OID "{\"home_dir\": \"$H/olga-vol3\"}")"
say "put /tmp/$N/blob3 after-move.bin"
say "bye"; exec 7>&-; sleep 1
echo "  what the open session printed:"; grep -v '^$' /tmp/$N/olga.out | sed 's/^/    /'
echo "  a new login of olga: ls -> [$(sfq $SP olga olga-secret <<< 'ls')]"
echo "  on disk: $(tree olga olga-vol2 olga-vol3 olga-vol3/first.bin olga-vol3/after-change.bin)"
echo "  the server's log for that session: $(slog $N 'invalid home dir' 1 | cut -c1-160)"

echo "== E5. the old dump loaded"
echo "  loaddata d1.json: $(rest $HP GET "/api/v1/loaddata?input_file=/tmp/$N/backups/d1.json")"
echo "  anna: $(user $HP $ID)"
echo "  anna logs in: ls -> [$(sfq $SP anna anna-secret <<< 'ls')]"
echo "  on disk: $(tree anna anna-vol2 anna-vol3)"

echo "== E6. owners as the sftp client shows them"
printf 'put /tmp/%s/blob3 own.bin\n' $N | sf $SP anna anna-secret > /dev/null
cp /tmp/$N/blob3 $H/anna/from-root.bin; cp /tmp/$N/blob3 $H/anna/from-77.bin; chown 77:88 $H/anna/from-77.bin
echo "  on disk: $(tree anna anna/own.bin anna/from-root.bin anna/from-77.bin)"
echo "  names on the host: uid 0 is $(getent passwd 0 | cut -d: -f1), uid 1501 is '$(getent passwd 1501 | cut -d: -f1)', uid 77 is '$(getent passwd 77 | cut -d: -f1)'"
echo "  anna's ls -l:"; sf $SP anna anna-secret <<< 'ls -l' | grep -v '^sftp>' | sed -E 's/ [A-Z][a-z]{2} [ 0-9]{2} [0-9:]{4,5} / (date) /' | sed 's/^/    /'

echo "== E7. what is left"
echo "  homes: $(ls $H | tr '\n' ' ')"
