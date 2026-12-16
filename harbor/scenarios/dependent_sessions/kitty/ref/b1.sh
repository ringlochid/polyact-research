#!/bin/bash
# B1: where a window opened with `kitten @ launch --cwd=...` starts. Leaves the test directories in /tmp/helper for B2.
. "$(dirname "$0")/lib.sh"
D=/tmp/helper; S=$D/kitty.sock
mkdir -p $D/real/sub $D/a $D/b $D/old $D/gone
[ -e $D/link ] || ln -s $D/real $D/link
cd $D
xup 2
kstart helper 2 --listen-on unix:$S -o allow_remote_control=yes
waitsock $S; P=$(cat $LAB/helper.pid)
src() { kc $S send-text --match id:1 "$1"; sleep 0.8; }
state() { kc $S ls | python3 -c '
import json, sys
w = [w for o in json.load(sys.stdin) for t in o["tabs"] for w in t["windows"] if w["id"] == 1][0]
print("   the user window: at_prompt", w["at_prompt"], "; foreground processes:", [(p["cwd"], " ".join(p["cmdline"])[:38]) for p in w["foreground_processes"]])'; }
# Opens the helper from the user's window with the given --cwd, lets its shell say where it is, closes it again.
helper() {
	local how=$1 id
	rm -f $D/where
	id=$(kc $S launch --match id:1 --type=window --cwd=$how --keep-focus 2>&1)
	sleep 1.3
	kc $S send-text --match id:$id "echo \"pwd: \$(pwd)   pwd -P: \$(pwd -P)\" > $D/where\\r"; sleep 0.8
	echo "   --cwd=$how -> $(cat $D/where 2>/dev/null || echo "no answer from window $id")"
	kc $S close-window --match id:$id; sleep 0.3
}
all() { for how in current last_reported oldest root; do helper $how; done; }

echo "== E1: the user is at the prompt, in a directory reached through a link (cd $D/link/sub)"
src "cd $D/link/sub\\r"; state; all
echo "== E2: a program runs in that directory (sleep 600)"
src 'sleep 600\r'; state; all
src '\x03'
echo "== E3: a program runs that started its child in another directory (parent in $D/a, child in $D/b)"
src "cd $D/a\\r"
src "python3 -c \"import subprocess; subprocess.run(['sleep','600'], cwd='$D/b')\"\\r"; sleep 0.5; state; all
src '\x03'
echo "== E4: the user is at the prompt in $D/old; the directory is renamed to $D/new from outside"
src "cd $D/old\\r"; mv $D/old $D/new; state; all
echo "== E5: a program runs in the renamed directory (sleep 600)"
src 'sleep 600\r'; state; all
src '\x03'
echo "== E6: the user is at the prompt in $D/gone; the directory is removed from outside"
src "cd $D/gone\\r"; rmdir $D/gone; state; all
echo "== E7: a program runs in the removed directory (sleep 600)"
src 'sleep 600\r'; state; all
src '\x03'
SH=$(pgrep -P $P | head -1)
echo "== E6b: the user is at the prompt in $D/app, a link to $D/store/rel1; the link is pointed at $D/store/rel2 from outside"
mkdir -p $D/store/rel1 $D/store/rel2; ln -sfn $D/store/rel1 $D/app
src "cd $D/app\\r"; ln -sfn $D/store/rel2 $D/app
echo "   the link now: $D/app -> $(readlink $D/app); the user's shell is in: $(readlink /proc/$SH/cwd)"
state; all
echo "   a program runs there now (sleep 600):"
src 'sleep 600\r'; state; all
src '\x03'
echo "== E6c: the user is at the prompt in $D/anew; the directory is removed and made anew under the same name from outside"
mkdir -p $D/anew; src "cd $D/anew\\r"; rm -rf $D/anew; mkdir $D/anew
echo "   the user's shell is in: $(readlink /proc/$SH/cwd)"
state; all
echo "   a program runs there now (sleep 600):"
src 'sleep 600\r'; state; all
src '\x03'
echo "== E6d: from the prompt in $D, one command line: cd $D/b && sleep 600"
src "cd $D\\r"; src "cd $D/b && sleep 600\\r"; state; all
src '\x03'
echo "== E8: what kitty printed during all this"
grep -v "HISTCONTROL" $LAB/helper.log | sed 's/^/    /'
endk $P
