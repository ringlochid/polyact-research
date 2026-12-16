#!/bin/bash
# A1: two kittys started with the same --listen-on path. Leaves the first one running (its socket file is gone):
# A3 works on it.
. "$(dirname "$0")/lib.sh"
D=/tmp/lobby; S=$D/kitty.sock
mkdir -p $D; cd $D
xup 1
echo "== E1: the first kitty, alone"
kstart first 1 --listen-on unix:$S -o allow_remote_control=yes
waitsock $S; F=$(cat $LAB/first.pid); echo "$F" > $D/first.pid
echo "first kitty: pid $F"
ls -la $D | grep sock
answering $S
echo "its own output:"; sed 's/^/    /' $LAB/first.log
echo "what a program on the lobby screen gets: $(kc $S ls | python3 -c 'import json,sys; d=json.load(sys.stdin); w=d[0]["tabs"][0]["windows"][0]; print(w["columns"], "columns,", w["lines"], "lines")') ; inside the window: $(kc $S send-text --match id:1 'stty size > /tmp/lobby/stty.txt\r'; sleep 0.8; cat /tmp/lobby/stty.txt 2>/dev/null) (lines columns) ; the X window: $(DISPLAY=:1 xdotool getwindowgeometry $(DISPLAY=:1 xdotool search --pid $F --class kitty | head -1) | grep Geometry | tr -s ' ')"

echo "== E2: a second kitty with the same command line"
kstart second 1 --listen-on unix:$S -o allow_remote_control=yes
sleep 3; N=$(cat $LAB/second.pid)
echo "second kitty: pid $N"
ps -o pid,stat,args -p $F,$N
echo "the second kitty's own output:"; sed 's/^/    /' $LAB/second.log
echo "X windows on the display:"; DISPLAY=:1 xdotool search --class kitty | while read w; do echo "    pid $(DISPLAY=:1 xdotool getwindowpid $w): $(DISPLAY=:1 xdotool getwindowname $w)"; done | sort
ls -la $D | grep sock
answering $S

echo "== E3: what programs in the windows of each are given as the address"
FS=$(pgrep -P $F | head -1); NS=$(pgrep -P $N | head -1)
echo "shell in the first kitty's window (pid $FS):"; shell_env $FS KITTY_LISTEN_ON KITTY_PID | sed 's/^/    /'
echo "shell in the second kitty's window (pid $NS):"; shell_env $NS KITTY_LISTEN_ON KITTY_PID | sed 's/^/    /'

echo "== E4: the second kitty is closed (SIGTERM, an ordinary end)"
endk $N; sleep 1
echo "first kitty: $(alive $F); second kitty: $(alive $N)"
echo "ls -la $D:"; ls -la $D | sed 's/^/    /'
answering $S
echo "the first kitty's listening socket, from /proc/net/unix:"; grep -a "$S" /proc/net/unix | sed 's/^/    /'
echo "the first kitty's own output since its start:"; sed 's/^/    /' $LAB/first.log
