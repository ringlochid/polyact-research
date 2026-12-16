#!/bin/bash
# A2: the ways a kitty ends, what is left at the socket path, and what the next start with the same command line
# meets. Uses the lobby directory and display of A1; every kitty started here is ended here.
. "$(dirname "$0")/lib.sh"
D=/tmp/lobby; S=$D/kitty.sock
cd $D
xup 1
start() { kstart "$1" "${2:-1}" --listen-on unix:$S -o allow_remote_control=yes; sleep 2.5; }
sock() { if [ -e $S ]; then echo "socket file: there ($(ls -la $S | cut -c1-10))"; else echo "socket file: not there"; fi; }

echo "== E1: ordinary ends"
start k1; P=$(cat $LAB/k1.pid); answering $S; sock
echo "-- SIGTERM"; endk $P; sleep 0.5; echo "kitty: $(alive $P)"; sock
start k2; P=$(cat $LAB/k2.pid); answering $S
echo "-- its last window is closed (kitten @ close-window)"; kc $S close-window; sleep 2; echo "kitty: $(alive $P)"; sock

echo "== E2: killed (SIGKILL), then started again with the same command line"
start k3; P=$(cat $LAB/k3.pid); answering $S
kill -KILL $P; sleep 1; echo "kitty: $(alive $P)"; sock
start k4; P=$(cat $LAB/k4.pid); echo "the new kitty: $(alive $P)"
echo "its own output:"; sed 's/^/    /' $LAB/k4.log
answering $S; sock

echo "== E3: that kitty, which runs without a socket, is closed in the ordinary way; then another start"
endk $P; sleep 0.5; echo "kitty: $(alive $P)"; sock
start k5; P=$(cat $LAB/k5.pid); answering $S; echo "its own output:"; sed 's/^/    /' $LAB/k5.log
endk $P; sleep 0.5; sock

echo "== E4: the display server goes away (a display of its own, :7)"
xup 7; X=$(cat $LAB/xvfb7.pid)
start k6 7; P=$(cat $LAB/k6.pid); answering $S; sock
echo "-- the display server is killed"; kill -KILL $X; sleep 2
echo "kitty: $(alive $P)"; sock
echo "kitty's last lines:"; tail -3 $LAB/k6.log | sed 's/^/    /'
echo "-- the display server is back, kitty is started again with the same command line"
rm -f /tmp/.X7-lock /tmp/.X11-unix/X7; xup 7
start k7 7; P=$(cat $LAB/k7.pid); echo "the new kitty: $(alive $P)"
echo "its own output:"; sed 's/^/    /' $LAB/k7.log
answering $S; sock
echo "-- the leftover file is removed by hand while that kitty runs: does it start listening?"
rm -f $S; sleep 1; answering $S
kill -TERM $P; sleep 1
echo "-- with the file removed before the start"
start k8 7; P=$(cat $LAB/k8.pid); answering $S; sock
endk $P; sleep 0.5; sock

echo "== E5: the display server is ended with SIGTERM instead"
start k9 7; P=$(cat $LAB/k9.pid); answering $S
kill -TERM $(cat $LAB/xvfb7.pid); sleep 2
echo "kitty: $(alive $P)"; sock; echo "kitty's last lines:"; tail -2 $LAB/k9.log | sed 's/^/    /'
rm -f $S; echo "(leftover file removed at the end of the test)"
