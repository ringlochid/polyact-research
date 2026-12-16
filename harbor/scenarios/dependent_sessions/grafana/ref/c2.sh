#!/bin/bash
# C2: the instance of C1 served on a unix socket, and what stopping it in different ways leaves. Goes on with
# instance gc, its ini and its data.
. "$(dirname "$0")/lib.sh"
N=gc; P=3103; S=/tmp/$N/grafana.sock
export MY_REFRESH=42s MY_HOME=/d/home
gstop $N
sock() { curl -s -m 5 --unix-socket $S http://x/api/health | tr -d '\n ' | cut -c1-70; }
sapi() { curl -s -m 10 -u admin:admin --unix-socket $S "http://x$1"; }
# Starts the instance and waits until it answers on the socket, or until the process has ended.
sstart() {
	: > /tmp/$N/grafana.log
	( cd /app; setsid nohup $G server --homepath /app --config /tmp/$N/grafana.ini "$@" >> /tmp/$N/grafana.log 2>&1 < /dev/null & )
	sleep 0.3
	for i in $(seq 1 80); do
		[ -n "$(sock)" ] && { echo "    started; health over the socket: $(sock)"; return 0; }
		[ -n "$(gpid $N)" ] || { echo "    the process ended. Last error: $(grep -E 'level=error|Error:|error:' /tmp/$N/grafana.log | tail -1 | sed -E 's/ t=[0-9T:.Z+-]+//' | cut -c1-240)"; return 1; }
		sleep 0.5
	done
	echo "    no answer on the socket after 40 s"; return 1
}
file() { if [ -e $S ] || [ -L $S ]; then stat -c '%A %U:%G %F' $S; else echo "(no file)"; fi; }

echo "== E1. switched to a socket in the ini"
printf '[server]\nprotocol = socket\nsocket = %s\n' $S >> /tmp/$N/grafana.ini
echo "  added to /tmp/gc/grafana.ini: [server] protocol = socket, socket = $S (http_port = $P is still in the file)"
sstart
echo "  the socket file: $(file)"
echo "  TCP port $P: $(curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:$P/api/health) (000 means no connection)"
echo "  log: $(glog $N 'HTTP Server Listen' 1)"
echo "  the data of the first question: keep is $(sapi /api/dashboards/uid/keep | js 'd.dashboard ? "there" : JSON.stringify(d)')"

echo "== E2. stopped with TERM, started again"
gstop $N TERM; echo "  after TERM: socket file: $(file)"
sstart

echo "== E3. killed with KILL, started again"
gstop $N KILL; echo "  after KILL: socket file: $(file)"
sstart
echo "  socket file after the failed start: $(file) ; a grafana process: $([ -n "$(gpid $N)" ] && echo running || echo none)"
echo "  started once more without touching anything:"; sstart
rm -f $S; echo "  the file removed by hand, then started:"; sstart

echo "== E3b. ended with QUIT, started again"
gstop $N QUIT; echo "  after QUIT: $(grep -m1 -o '^SIGQUIT: quit' /tmp/$N/grafana.log) ; socket file: $(file)"
sstart
rm -f $S; echo "  the file removed by hand, then started:"; sstart

echo "== E4. something else at the socket path"
gstop $N TERM
echo "not a socket" > $S; echo "  a plain file at the path: $(file)"; sstart; rm -f $S
mkdir -p /tmp/$N/gone; ln -s /tmp/$N/gone/none.sock $S; echo "  a symbolic link to a path that does not exist: $(file)"; sstart; gstop $N TERM; rm -f $S /tmp/$N/gone/none.sock

echo "== E5. a second instance with the same socket path while the first runs"
sstart
mkdir -p /tmp/gc2; sed 's#/tmp/gc/data#/tmp/gc2/data#g' /tmp/$N/grafana.ini > /tmp/gc2/grafana.ini
( cd /app; timeout 60 $G server --homepath /app --config /tmp/gc2/grafana.ini > /tmp/gc2/grafana.log 2>&1 )
echo "  the second (own data directory, the same socket path) ended. Its last error: $(grep -E 'Error:|error:' /tmp/gc2/grafana.log | tail -1 | sed -E 's/ t=[0-9T:.Z+-]+//' | cut -c1-230)"
echo "  socket file: $(file) ; the first instance: $([ -n "$(gpid $N)" ] && echo running || echo gone) ; health over the socket: $(sock)"
rm -rf /tmp/gc2

echo "== E6. which of the three sources can make the switch (the ini put back to http first)"
gstop $N TERM
sed -i '/^\[server\]$/{N;N;/protocol = socket/d}' /tmp/$N/grafana.ini
echo "  ini back to http_port $P only; GF_SERVER_PROTOCOL=socket GF_SERVER_SOCKET=$S in the environment:"
GF_SERVER_PROTOCOL=socket GF_SERVER_SOCKET=$S sstart; echo "    TCP port $P: $(curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:$P/api/health)"; gstop $N TERM
echo "  the same variables and cfg:server.protocol=http on the command line:"
: > /tmp/$N/grafana.log; GF_SERVER_PROTOCOL=socket GF_SERVER_SOCKET=$S gstart $N $P cfg:server.protocol=http && echo "    TCP port $P: $(curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:$P/api/health) ; socket file: $(file)"
gstop $N TERM

echo "== E7. what is left for the next question"
gstart $N $P; echo "  the instance runs on TCP port $P again (ini as after the first question); keep is $(api $P GET /api/dashboards/uid/keep | js 'd.dashboard ? "there" : JSON.stringify(d)'); socket file: $(file)"
