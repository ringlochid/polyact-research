#!/bin/bash
# B2: terminals opened by running the --single-instance command again. Uses the lobby's socket path and display (A)
# and the test directories of B1.
. "$(dirname "$0")/lib.sh"
L=/tmp/lobby; S=$L/kitty.sock; D=/tmp/helper; T=/tmp/tech
mkdir -p $T/t1 $D/real/sub $D/away; [ -e $D/link ] || ln -s $D/real $D/link
xup 1
tech() { DISPLAY=:1 "$KITTY" --single-instance --instance-group tech --listen-on unix:$S -o allow_remote_control=yes "$@"; }
ms() { echo $(( ($(date +%s%N) - $1) / 1000000 )); }
wins() { kc $S ls | python3 -c '
import json, sys
d = json.load(sys.stdin)
print("os windows:", len(d))
for o in d:
    for t in o["tabs"]:
        for w in t["windows"]:
            print("   os-window", o["id"], "window", w["id"], "pid", w["pid"], "cwd", w["cwd"], "columns", w["columns"])'; }

echo "== E1: what is at the socket path before the start"
if [ -e $S ]; then echo "a socket file is there: $(answering $S)"; else echo "no file at $S"; fi
pgrep -af "launcher/kitty .*--listen-on unix:$S" | sed 's/^/   running with this path: /'
echo "== E2: the technicians' kitty is started"
cd $T
TICKET=first DISPLAY=:1 setsid nohup "$KITTY" --single-instance --instance-group tech --listen-on unix:$S -o allow_remote_control=yes > $LAB/tech.log 2>&1 < /dev/null &
sleep 0.2; waitsock $S; P=$(pgrep -f "launcher/kitty --single-instance --instance-group tech" | head -1)
echo "technicians' kitty: pid $P"; answering $S; wins
echo "its abstract socket: $(grep -a "kitty-ipc" /proc/net/unix | awk '{print $NF}')"

echo "== E3: the same command again, from another directory, with a ticket variable and extra options"
cd $T/t1; start=$(date +%s%N)
TICKET=4711 tech -o font_size=30 --title ticket-4711 > $LAB/again.log 2>&1; echo "the command returned $? after $(ms $start) ms and printed: $(head -c 200 $LAB/again.log)"
sleep 1.5; wins
N=$(kc $S ls | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[-1]["tabs"][0]["windows"][0]["pid"])')
echo "kitty processes with the group: $(pgrep -fc "launcher/kitty --single-instance --instance-group tech")"
echo "environment of the shell in the first window (pid $(pgrep -P $P | head -1)):"; shell_env "$(pgrep -P $P | head -1)" TICKET | sed 's/^/    /'
echo "environment of the shell in the new window (pid $N):"; shell_env $N TICKET | sed 's/^/    /'
echo "X window names: $(DISPLAY=:1 xdotool search --pid $P --class kitty | while read w; do DISPLAY=:1 xdotool getwindowname $w; done | tr '\n' ';')"

echo "== E4: from a directory reached through a link, a renamed one, a removed one"
opened_in() { sleep 1.5; kc $S ls | python3 -c 'import json,sys; d=json.load(sys.stdin); w=d[-1]["tabs"][0]["windows"][0]; print("   os windows now:", len(d), "; the newest starts in", w["cwd"])'; }
cd $D/link/sub; echo "shell is in $(pwd) (physical $(pwd -P))"; tech > $LAB/e4a.log 2>&1; echo "   returned $? $(head -c 150 $LAB/e4a.log)"; opened_in
mkdir -p $D/old2; cd $D/old2; mv $D/old2 $D/new2; echo "shell is in a directory renamed to $D/new2"; tech > $LAB/e4b.log 2>&1; echo "   returned $? $(head -c 150 $LAB/e4b.log)"; opened_in
mkdir -p $D/gone2; cd $D/gone2; rmdir $D/gone2; echo "shell is in a directory that was removed"; tech > $LAB/e4c.log 2>&1; echo "   returned $? $(head -c 150 $LAB/e4c.log)"; opened_in
cd $T

echo "== E5: the technicians' kitty is suspended (SIGSTOP); the command is run three times"
before=$(kc $S ls | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))'); echo "os windows before: $before"
kill -STOP $P
for i in 1 2 3; do
	start=$(date +%s%N); timeout 6 "$KITTY" --single-instance --instance-group tech --title "while-suspended-$i" > $LAB/susp$i.log 2>&1 < /dev/null; code=$?
	echo "   run $i: returned $code after $(ms $start) ms; printed: '$(head -c 150 $LAB/susp$i.log)'"
done
start=$(date +%s%N); kc $S ls > /dev/null 2> $LAB/susp-ls.err; echo "kitten @ ls on its socket meanwhile: exit $? after $(ms $start) ms: $(cat $LAB/susp-ls.err)"
echo "== E6: more runs while it is still suspended"
for i in 4 5 6 7 8; do
	start=$(date +%s%N); DISPLAY=:1 timeout 6 "$KITTY" --single-instance --instance-group tech --title "while-suspended-$i" > $LAB/susp$i.log 2>&1 < /dev/null; code=$?
	echo "   run $i: returned $code after $(ms $start) ms $([ $code = 124 ] && echo '(stopped by the test after 6 s: it had not returned)')"
done
echo "== E7: kitty runs again (SIGCONT)"
kill -CONT $P; sleep 3
wins | head -1
echo "  X windows named while-suspended-N: $(DISPLAY=:1 xdotool search --name 'while-suspended' 2>/dev/null | while read w; do DISPLAY=:1 xdotool getwindowname $w; done | sort | tr '\n' ' ')"
echo "== E8: the end"
endk $P; sleep 0.5; echo "technicians' kitty: $(alive $P)"; ls -la $L | grep -c "kitty.sock" | sed 's/^/socket files at the path: /'
