#!/bin/bash
# C3: locking the root account down: api root_access=off, new root credentials, a root name that a user has, and
# credentials that are too short. Goes on with the server of c1.sh and c2.sh (/tmp/ms, port 9103).
. "$(dirname "$0")/lib.sh"
W=/tmp/ms; use $W 9103
as() { local a=$1; shift; $MC --no-color "$@" 2>&1 | grep -v '^$' | sed -E 's/^\[[^]]*\] *//' | head -${LINES_MAX:-2} | tr '\n' ' ' | cut -c1-230; echo; }
{
echo "== E1. two more accounts"
m admin user add m alice alicesecret1; m admin policy attach m readwrite --user alice
m admin user add m bob bobsecret123; m admin policy attach m consoleAdmin --user bob
$MC alias set alice http://127.0.0.1:9103 alice alicesecret1 > /dev/null 2>&1; $MC alias set bob http://127.0.0.1:9103 bob bobsecret123 > /dev/null 2>&1

echo "== E2. api root_access=off"
echo "  root: mc admin config set m api root_access=off:"; m admin config set m api root_access=off | sed 's/^/    /'
echo "  at once, no restart:"
echo "    root: mc ls m: $(as m ls m)"
echo "    root: mc admin info m: $(as m admin info m)"
echo "    root: mc admin config set m api root_access=on: $(as m admin config set m api root_access=on)"
echo "    root: mc admin service restart m --json: $($MC --no-color admin service restart m --json 2>&1 | grep -o '"status":"[a-z]*"\|"message":"[^"]*"' | tr '\n' ' ')"
echo "    alice (readwrite): mc ls: $(as alice ls alice)"
echo "    alice: mc admin config set alice api root_access=on: $(as alice admin config set alice api root_access=on)"
echo "    bob (consoleAdmin): mc admin config set bob api root_access=on: $(as bob admin config set bob api root_access=on)"
echo "    root again: mc ls m: $(as m ls m)"

echo "== E3. locked out with no other administrator"
m admin user remove m bob
m admin config set m api root_access=off > /dev/null
echo "  bob removed, root_access=off set again ; root: mc ls m: $(as m ls m)"
mstop $W; mstart $W 9103
echo "  after stopping and starting the server: root: mc ls m: $(as m ls m)"
mstop $W; mstart $W 9103 MINIO_API_ROOT_ACCESS=on
echo "  started with MINIO_API_ROOT_ACCESS=on: root: mc ls m: $(as m ls m)"
echo "    mc admin config get m api:"; m admin config get m api | sed -E 's/^(api ).*(root_access=[a-z]*).*/\1... \2 .../' | sed 's/^/      /'
echo "    root: mc admin config set m api root_access=on: $(as m admin config set m api root_access=on)"
mstop $W; mstart $W 9103
echo "  started without the variable: root: mc ls m: $(as m ls m)"

echo "== E4. new root credentials at the next start"
mstop $W; ROOTU=newroot ROOTP=newsecret123 mstart $W 9103 MINIO_ROOT_USER=newroot MINIO_ROOT_PASSWORD=newsecret123
echo "  started with MINIO_ROOT_USER=newroot and a new password:"
echo "    the new root: mc ls m: $(as m ls m)"
echo "    the old root (labadmin): $($MC --no-color alias set old http://127.0.0.1:9103 labadmin labsecret123 2>&1 | cut -c1-200)"
echo "    alice with her own secret: mc ls: $(as alice ls alice)"
echo "    users: $(m admin user ls m | tr -s ' ' | tr '\n' ';') ; settings: $(m admin config get m site) ; targets $(arns)"

echo "== E5. the root name is one that a user has"
mstop $W; ROOTU=alice ROOTP=rootalice123 mstart $W 9103 MINIO_ROOT_USER=alice MINIO_ROOT_PASSWORD=rootalice123
: > $W/before.log; cp $W/server.log $W/before.log
echo "  started with MINIO_ROOT_USER=alice and the password rootalice123:"
echo "    alice with the root password: mc admin info: $(LINES_MAX=1 as m admin info m)"
echo "    alice with her own secret: mc ls: $(as alice ls alice)"
echo "    lines of the server log that name alice or a clash: $(grep -c -i 'alice\|conflict\|clash\|same as' $W/server.log)"
echo "    users (asked as root): $(m admin user ls m | tr -s ' ' | tr '\n' ';')"
mstop $W; mstart $W 9103
echo "  started with the first root again: alice with her own secret: mc ls: $(as alice ls alice)"

echo "== E6. credentials that are too short"
mstop $W; : > $W/server.log
( cd $W; env MINIO_ROOT_USER=ab MINIO_ROOT_PASSWORD=short setsid nohup /app/minio server $W/data --address 127.0.0.1:9103 --console-address 127.0.0.1:9113 >> $W/server.log 2>&1 < /dev/null & echo $! > $W/pid ); sleep 3
echo "  started with MINIO_ROOT_USER=ab MINIO_ROOT_PASSWORD=short: the server is $(alive $(cat $W/pid) && echo running || echo not running)"
grep -v '^$' $W/server.log | head -6 | cut -c1-200 | sed 's/^/    /'
( cd $W; env MINIO_ROOT_USER=labadmin MINIO_ROOT_PASSWORD=short12 setsid nohup /app/minio server $W/data --address 127.0.0.1:9103 --console-address 127.0.0.1:9113 > $W/short.log 2>&1 < /dev/null & echo $! > $W/pid ); sleep 3
echo "  a password of 7 characters: the server is $(alive $(cat $W/pid) && echo running || echo not running)"
mstart $W 9103
echo "  started with the first root again: mc ls m: $(as m ls m)"
} 2>&1 | ids
