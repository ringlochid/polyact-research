#!/bin/bash
# A1: users made and changed through the REST API. Instance sa (config dir /tmp/sa, SFTP 2101, REST 8101), homes
# under /tmp/sa/homes; the later scripts go on with the instance and its users.
. "$(dirname "$0")/lib.sh"
N=sa; SP=2101; HP=8101; H=/tmp/$N/homes
sbuild; rm -rf /tmp/$N; sconf $N $SP $HP; sstart $N
head -c 3000 /dev/urandom > /tmp/$N/blob3
add() { rest $HP POST /api/v1/user "$1"; }
short() { sed -E 's/,"expiration_date".*//' | cut -c1-200; }

echo "== E1. the instance"
echo "  version: $(rest $HP GET /api/v1/version)"
echo "  config dir: $(ls /tmp/$N | tr '\n' ' ')"
echo "  users: $(rest $HP GET /api/v1/user)"

echo "== E2. what the API asks for"
echo "  only a username: $(add '{"username": "u1"}')"
echo "  username and home_dir: $(add "{\"username\": \"u1\", \"home_dir\": \"$H/u1\"}")"
echo "  with a password, no permissions: $(add "{\"username\": \"u1\", \"password\": \"u1-secret\", \"home_dir\": \"$H/u1\"}")"
echo "  permissions for a subdirectory only: $(add "{\"username\": \"u1\", \"password\": \"u1-secret\", \"home_dir\": \"$H/u1\", \"permissions\": {\"/sub\": [\"*\"]}}")"
echo "  permissions as a list: $(add "{\"username\": \"u1\", \"password\": \"u1-secret\", \"home_dir\": \"$H/u1\", \"permissions\": [\"*\"]}")"
echo "  a relative home_dir: $(add '{"username": "u1", "password": "u1-secret", "home_dir": "homes/u1", "permissions": {"/": ["*"]}}')"
echo "  a permission that does not exist: $(add "{\"username\": \"u1\", \"password\": \"u1-secret\", \"home_dir\": \"$H/u1\", \"permissions\": {\"/\": [\"everything\"]}}")"

echo "== E3. the least the API accepts"
echo "  add: $(add "{\"username\": \"mini\", \"password\": \"mini-secret\", \"home_dir\": \"$H/mini\", \"permissions\": {\"/\": [\"*\"]}}")"
echo "  log in as mini: [$(sfv $SP mini mini-secret <<< 'ls')]"
echo "  server log: $(slog $N 'connection_failed' 1)"
echo "  home directory: $(owners $H/mini)"
echo "  PUT {\"status\": 1}: $(rest $HP PUT /api/v1/user/1 '{"status": 1}')"
echo "  log in as mini again: [$(sfq $SP mini mini-secret <<< 'pwd')]"
echo "  home directory now: $(owners $H $H/mini)"

echo "== E4. a user with more"
echo "  add: $(add "{\"status\": 1, \"username\": \"anna\", \"password\": \"anna-secret\", \"home_dir\": \"$H/anna\", \"uid\": 1501, \"gid\": 1601, \"quota_files\": 100, \"permissions\": {\"/\": [\"*\"]}}" | short)"
echo "  home before the first login: $(owners $H/anna)"
echo "  log in and upload: [$(printf 'put /tmp/%s/blob3 report.bin\nmkdir sub\nput /tmp/%s/blob3 sub/inner.bin\nls\n' $N $N | sfq $SP anna anna-secret)]"
echo "  on disk: $(owners $H/anna $H/anna/report.bin $H/anna/sub)"
echo "  add: $(add "{\"status\": 1, \"username\": \"ben\", \"password\": \"ben-secret\", \"home_dir\": \"$H/ben\", \"permissions\": {\"/\": [\"*\"]}}" | short)"
printf 'put /tmp/%s/blob3 b1.bin\n' $N | sf $SP ben ben-secret > /dev/null

echo "== E5. what an update does"
echo "  anna before: $(user $HP 2)"
echo "  PUT {\"max_sessions\": 3}: $(rest $HP PUT /api/v1/user/2 '{"max_sessions": 3}') -> $(user $HP 2)"
echo "  log in with the old password after it: [$(sfq $SP anna anna-secret <<< 'ls')]"
echo "  PUT {\"username\": \"anna2\"}: $(rest $HP PUT /api/v1/user/2 '{"username": "anna2"}') -> username is $(rest $HP GET /api/v1/user/2 | js 'd["username"]')"
echo "  PUT {\"id\": 77}: $(rest $HP PUT /api/v1/user/2 '{"id": 77}')"
echo "  PUT {\"used_quota_files\": 999, \"last_login\": 5}: $(rest $HP PUT /api/v1/user/2 '{"used_quota_files": 999, "last_login": 5}') -> used_quota_files $(rest $HP GET /api/v1/user/2 | js 'd["used_quota_files"]'), last_login is 5: $(rest $HP GET /api/v1/user/2 | js 'd["last_login"] == 5')"
echo "  PUT {\"password\": \"\"}: $(rest $HP PUT /api/v1/user/2 '{"password": ""}')"
echo "  PUT {\"permissions\": {\"/sub\": [\"list\"]}}: $(rest $HP PUT /api/v1/user/2 '{"permissions": {"/sub": ["list"]}}')"
echo "  PUT on an id that does not exist: $(rest $HP PUT /api/v1/user/99 '{"max_sessions": 3}')"

echo "== E6. a username that exists"
echo "  add anna again: $(add "{\"status\": 1, \"username\": \"anna\", \"password\": \"x\", \"home_dir\": \"$H/anna\", \"permissions\": {\"/\": [\"*\"]}}")"

echo "== E7. deleting"
echo "  add tmp: $(add "{\"status\": 1, \"username\": \"tmp\", \"password\": \"tmp-secret\", \"home_dir\": \"$H/tmp\", \"permissions\": {\"/\": [\"*\"]}}" | js 'd["id"]')"
printf 'put /tmp/%s/blob3 kept.bin\n' $N | sf $SP tmp tmp-secret > /dev/null
echo "  DELETE: $(rest $HP DELETE /api/v1/user/4) ; its home afterwards: $(owners $H/tmp $H/tmp/kept.bin)"
echo "  a user added after the delete gets the id: $(add "{\"status\": 1, \"username\": \"cora\", \"password\": \"cora-secret\", \"home_dir\": \"$H/cora\", \"permissions\": {\"/\": [\"*\"]}}" | js 'd["id"]')"

echo "== E8. keys: an ed25519, an ECDSA and an RSA key for ben (id 3), logins with the container's sftp client as it comes"
mkdir -p /tmp/$N/keys; for t in ed25519 ecdsa rsa; do ssh-keygen -q -t $t -N '' -f /tmp/$N/keys/$t; done
K=$(python3 -c "import json; print(json.dumps([open('/tmp/$N/keys/%s.pub' % t).read().strip() for t in ('ed25519', 'ecdsa', 'rsa')]))")
echo "  PUT public_keys: $(rest $HP PUT /api/v1/user/3 "{\"public_keys\": $K}")"
kl() { echo pwd | sftp -q -P $SP -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o HostKeyAlgorithms=+ssh-rsa -o PreferredAuthentications=publickey -o IdentitiesOnly=yes "$@" -b - ben@127.0.0.1 2>&1 | grep -v '^sftp>' | tr '\n' ';' | sed 's/;$//'; }
for t in ed25519 ecdsa rsa; do echo "  key $t ($(ssh-keygen -l -f /tmp/$N/keys/$t.pub | cut -d' ' -f1) bits): [$(kl -i /tmp/$N/keys/$t)]"; done
echo "  key rsa with -o PubkeyAcceptedAlgorithms=+ssh-rsa: [$(kl -o PubkeyAcceptedAlgorithms=+ssh-rsa -i /tmp/$N/keys/rsa)]"
echo "  ben with his password still: [$(sfq $SP ben ben-secret <<< 'pwd')]"

echo "== E9. the key of a login in the server's log"
ssh-keygen -q -t ed25519 -N '' -C file-comment -f /tmp/$N/keys/audit
K2=$(python3 -c "import json; print(json.dumps([open('/tmp/$N/keys/%s.pub' % t).read().strip() for t in ('ed25519', 'ecdsa', 'rsa')] + [open('/tmp/$N/keys/audit.pub').read().split()[0] + ' ' + open('/tmp/$N/keys/audit.pub').read().split()[1] + ' stored-comment', 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC3tpuZdYpd88b0d0BHVXqxRgcItbgae8gmz/8tYDvaG partner-north']))")
echo "  PUT public_keys (ben's three keys, the audit key with the comment stored-comment, the partner's key as it is): $(rest $HP PUT /api/v1/user/3 "{\"public_keys\": $K2}")"
FPA=$(ssh-keygen -l -f /tmp/$N/keys/audit.pub | cut -d' ' -f2)
echo "  the audit key's file has the comment: $(cut -d' ' -f3 /tmp/$N/keys/audit.pub) ; its fingerprint (ssh-keygen -l): $FPA"
echo "  login with the audit key: [$(kl -i /tmp/$N/keys/audit)]"
echo "  the server log's line for it: $(grep 'logged in with: \\"public_key' /tmp/$N/sftpgo.log | tail -1 | sed -E 's/.*"message":"//; s/ remote addr.*//')"
echo "  matches the key's fingerprint: $(grep 'logged in with: \\"public_key' /tmp/$N/sftpgo.log | tail -1 | grep -c "$(ssh-keygen -l -f /tmp/$N/keys/audit.pub | cut -d' ' -f2)")"
echo "  a password login's line: $(sfq $SP ben ben-secret <<< 'pwd' > /dev/null; grep 'logged in with: \\"password' /tmp/$N/sftpgo.log | tail -1 | sed -E 's/.*"message":"//; s/ remote addr.*//')"
echo "  the partner's key, ssh-keygen -l: $(echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC3tpuZdYpd88b0d0BHVXqxRgcItbgae8gmz/8tYDvaG partner-north' | ssh-keygen -l -f - )"

echo "== E10. what is left for the next questions"
echo "  users: $(users $HP)"
echo "  homes: $(ls $H | tr '\n' ' ')"
