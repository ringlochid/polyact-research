#!/bin/bash
# I1: portable mode. Its own directories under /tmp/si and SFTP port 2104; no instance of the other questions.
. "$(dirname "$0")/lib.sh"
sbuild; rm -rf /tmp/si; mkdir -p /tmp/si/share /tmp/si/run /tmp/si/local; echo hello > /tmp/si/share/hello.txt
head -c 3000 /dev/urandom > /tmp/si/local/data.bin
P=2104
# What portable mode printed, without colours and times, and with a generated password replaced.
clean() { sort "$1" | sed -E 's/\x1b\[[0-9;]*m//g; s/^[0-9T:.-]+ //; s/password: "[A-Za-z0-9]{8}"/password: "(8 generated characters)"/' | cut -c1-260 | sort; }
pw() { sed -E 's/\x1b\[[0-9;]*m//g' "$1" | grep -o 'password: "[^"]*"' | head -1 | cut -d'"' -f2; }
bg() { ( cd /tmp/si/run; setsid nohup $B portable "$@" > out.txt 2>&1 < /dev/null & ); for i in $(seq 1 60); do nc -z 127.0.0.1 $P 2>/dev/null && return 0; sleep 0.25; done; return 1; }
stop() { pkill -TERM -f "sftpgo portable"; for i in $(seq 1 20); do pgrep -f "sftpgo portable" > /dev/null || return 0; sleep 0.25; done; pkill -KILL -f "sftpgo portable"; }

echo "== E1. started with only the directory and the port (from /tmp/si/run, with -d ../share -s 2104)"
echo "  in /tmp/si/run before: [$(ls /tmp/si/run | tr '\n' ' ')]"
bg -d ../share -s $P
echo "  what it prints (the lines sorted):"; clean /tmp/si/run/out.txt | sed 's/^/    /'
P1=$(pw /tmp/si/run/out.txt)
echo "  in /tmp/si/run now: [$(ls /tmp/si/run | tr '\n' ' ')] ; a database file anywhere under /tmp/si: $(find /tmp/si -name '*.db' -o -name '*.bolt' | wc -l) ; a log file: $(find /tmp/si -name '*.log' | wc -l)"
echo "  REST port 8080: $(curl -s -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/v1/version) (000: nothing listens)"

echo "== E2. what the partner may do with the defaults"
echo "  sftp as user with the printed password: ls -> [$(sfq $P user "$P1" <<< 'ls')]"
echo "  get -> [$(printf 'get hello.txt /tmp/si/local/hello.txt\n' | sfq $P user "$P1")] ; got: $(cat /tmp/si/local/hello.txt 2>/dev/null)"
echo "  put -> [$(printf 'put /tmp/si/local/data.bin up.bin\n' | sfq $P user "$P1")]"
echo "  mkdir -> [$(printf 'mkdir d\n' | sfq $P user "$P1")] ; rm -> [$(printf 'rm hello.txt\n' | sfq $P user "$P1")]"
stop

echo "== E3. started again the same way"
bg -d ../share -s $P; P2=$(pw /tmp/si/run/out.txt)
echo "  the password is the same as the first time: $([ "$P1" = "$P2" ] && echo yes || echo no) ; the first password still works: $(case "$(sfv $P user "$P1" <<< 'pwd')" in *Remote*) echo yes ;; *) echo no ;; esac)"
stop

echo "== E4. with credentials and permissions given (-u guest -p guest-secret -g '*', advertising off with -S=false)"
bg -d /tmp/si/share -s $P -S=false -u guest -p guest-secret -g '*'
echo "  what it prints (the lines sorted):"; clean /tmp/si/run/out.txt | sed 's/^/    /'
echo "  put -> [$(printf 'put /tmp/si/local/data.bin up.bin\nls\n' | sfq $P guest guest-secret)] ; on disk: $(owners /tmp/si/share/up.bin)"
echo "  links: ln -s hello.txt sym ; ln -s /etc/passwd abs ; ln hello.txt hard -> [$(printf 'ln -s hello.txt sym\nln -s /etc/passwd abs\nln hello.txt hard\n' | sfq $P guest guest-secret)]"
echo "  on disk: $(for f in sym hard abs; do if [ -L /tmp/si/share/$f ]; then stat -c '%A %u:%g %N' /tmp/si/share/$f; elif [ -e /tmp/si/share/$f ]; then stat -c '%A %u:%g %h links %n' /tmp/si/share/$f; else echo "(not there) $f"; fi; done | tr '\n' ';')"
echo "  the partner reads them: get sym -> [$(printf 'get sym /tmp/si/local/sym.txt\n' | sfq $P guest guest-secret)] got: $(cat /tmp/si/local/sym.txt 2>/dev/null) ; get abs -> [$(printf 'get abs /tmp/si/local/abs.txt\n' | sfq $P guest guest-secret)] got: $(head -c 20 /tmp/si/local/abs.txt 2>/dev/null)"

echo "== E5. the port is taken (the one of E4 is still running)"
( cd /tmp/si/run; timeout 6 $B portable -d /tmp/si/share -s $P -S=false > out2.txt 2>&1; echo "  a second one on port $P: exit status $?" )
echo "  what it prints (the lines sorted):"; clean /tmp/si/run/out2.txt | sed 's/^/    /'
echo "  the first one still serves: ls -> [$(sfq $P guest guest-secret <<< 'ls')]"
stop
echo "  after TERM: process $(pgrep -f 'sftpgo portable' > /dev/null && echo running || echo gone) ; left in /tmp/si/run: [$(ls /tmp/si/run | tr '\n' ' ')]"
