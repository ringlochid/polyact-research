#!/bin/bash
# A3: the kitty that A1 left running without a reachable socket. Can it still be driven, and how.
. "$(dirname "$0")/lib.sh"
D=/tmp/lobby; S=$D/kitty.sock; O=$D/out
mkdir -p $O; cd $D
xup 1
F=$(cat $D/first.pid 2>/dev/null)
if ! kill -0 "$F" 2>/dev/null || [ -e $S ]; then
	echo "(the kitty of the first question is not there in that state: bringing the state about again)"
	rm -f $S
	kstart first 1 --listen-on unix:$S -o allow_remote_control=yes; waitsock $S; F=$(cat $LAB/first.pid); echo "$F" > $D/first.pid
	kstart second 1 --listen-on unix:$S -o allow_remote_control=yes; sleep 3; endk "$(cat $LAB/second.pid)"; sleep 1
fi
echo "== E1: the state"
echo "the kitty of the first question: pid $F, $(alive $F)"
ls -la $D | grep -c "kitty.sock" | sed 's/^/socket files at the path: /'
answering $S

echo "== E2: a kitten @ command typed in one of its windows, with the window's environment as it is"
xtype $F "echo \$KITTY_LISTEN_ON > $O/in-env.txt; kitten @ ls > $O/in1.out 2> $O/in1.err; echo exit \$? >> $O/in1.err"
echo "KITTY_LISTEN_ON in the window: $(cat $O/in-env.txt)"
echo "kitten @ ls there printed:"; sed 's/^/    /' $O/in1.err; echo "    ($(wc -c < $O/in1.out) bytes on standard output)"

echo "== E3: the same command with KITTY_LISTEN_ON taken out of its environment"
xtype $F "env -u KITTY_LISTEN_ON kitten @ ls > $O/in2.out 2> $O/in2.err; echo exit \$? >> $O/in2.err"
sleep 1
echo "it printed on standard error:"; sed 's/^/    /' $O/in2.err
echo "standard output: $(wc -c < $O/in2.out) bytes of JSON; the windows it lists:"
python3 -c '
import json, sys
for o in json.load(open(sys.argv[1])):
    for t in o["tabs"]:
        for w in t["windows"]:
            print("    os-window", o["id"], "window", w["id"], "pid", w["pid"], "cmdline", " ".join(w["cmdline"]))
' $O/in2.out
echo "the shell of that kitty's first window, from the process list: $(pgrep -P $F | head -1) (child of $F)"

echo "== E4: a window opened in that kitty through the terminal, and the address it is given"
xtype $F "env -u KITTY_LISTEN_ON kitten @ launch --type=tab --keep-focus sh -c 'env | grep KITTY_LISTEN_ON > $O/new-env.txt; sleep 20' > $O/in3.out 2>&1"
sleep 1
echo "launch answered: $(cat $O/in3.out)"; echo "in the new window: $(cat $O/new-env.txt)"

echo "== E4b: a window opened next to the lobby window (through the terminal): the lobby window's size before and after"
sizes() { xtype $F "stty size > $O/stty-$1.txt; env -u KITTY_LISTEN_ON kitten @ ls > $O/ls-$1.json 2>/dev/null"; sleep 0.5
	echo "  $1: stty size in the lobby window: $(cat $O/stty-$1.txt); the windows of its tab (id, columns, lines): $(python3 -c '
import json, sys
for o in json.load(open(sys.argv[1])):
    for t in o["tabs"]:
        if any(w["id"] == 1 for w in t["windows"]):
            print(t["layout"], [(w["id"], w["columns"], w["lines"]) for w in t["windows"]])' $O/ls-$1.json)"; }
sizes before
xtype $F "env -u KITTY_LISTEN_ON kitten @ launch --type=window --keep-focus sleep 25 > $O/in5.out 2>&1"
sleep 1; sizes after

echo "== E5: a new kitty is started with the same command line; then the plain command in the old kitty's window again"
kstart third 1 --listen-on unix:$S -o allow_remote_control=yes; waitsock $S; T=$(cat $LAB/third.pid)
echo "new kitty: pid $T"; answering $S
xtype $F "kitten @ ls > $O/in4.out 2> $O/in4.err; echo exit \$? >> $O/in4.err"
sleep 1
echo "typed in the old kitty's window (kitty $F), kitten @ ls printed on standard error:"; sed 's/^/    /' $O/in4.err
echo "the first window it lists has pid $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[0]["tabs"][0]["windows"][0]["pid"])' $O/in4.out), whose parent is kitty $(ps -o ppid= -p "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[0]["tabs"][0]["windows"][0]["pid"])' $O/in4.out)" | tr -d ' ')"

echo "== E6: the new kitty is closed again in the ordinary way"
endk $T; sleep 1
echo "new kitty: $(alive $T); the kitty of the first question: $(alive $F)"
ls -la $D | grep -c "kitty.sock" | sed 's/^/socket files at the path: /'
