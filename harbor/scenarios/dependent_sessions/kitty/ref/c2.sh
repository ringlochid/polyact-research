#!/bin/bash
# C2: what a reload does to the kitty of C1: with changed files, with files missing. Leaves that kitty running with a
# window from before the reloads (1) and one opened after the first reload (2), files restored: C3 works on it.
. "$(dirname "$0")/lib.sh"
C=/tmp/lobbyconf; S=$C/control.sock
P=$(cat $C/kitty.pid 2>/dev/null)
if ! kill -0 "$P" 2>/dev/null; then echo "(the kitty of the question before is not running: run c1.sh first)"; exit 1; fi
SHELLS='
import json, sys
d = json.load(sys.stdin)
ws = [w for o in d for t in o["tabs"] for w in t["windows"]]
shells = [w for w in ws if "show_error" not in " ".join(w["cmdline"])]
errors = [w for w in ws if "show_error" in " ".join(w["cmdline"])]
mode = sys.argv[1]
if mode == "ids": print(" ".join(str(w["id"]) for w in shells))
elif mode == "errors": print(len(errors))
elif mode == "cells": print("    " + "; ".join("window %d: %d columns, %d lines, LOBBY_ROLE given %s" % (w["id"], w["columns"], w["lines"], w["env"].get("LOBBY_ROLE")) for w in shells))
elif mode == "pid": print([w["pid"] for w in shells if str(w["id"]) == sys.argv[2]][0])
'
wids() { kc $S ls | python3 -c "$SHELLS" ids; }
errwins() { kc $S ls | python3 -c "$SHELLS" errors; }
wpid() { kc $S ls | python3 -c "$SHELLS" pid $1; }
colors() { kc $S get-colors --match id:$1 | grep -E "^(foreground|background|cursor|selection_background) " | tr -s ' ' | tr '\n' ';'; }
show() { for w in $(wids); do echo "    window $w: $(colors $w)"; done; kc $S ls | python3 -c "$SHELLS" cells; echo "    windows titled 'Errors parsing configuration': $(errwins)"; }
mark() { LOGLINES=$(wc -l < $LAB/conf.log); }
printed() { echo "    kitty printed: $(tail -n +$((LOGLINES + 1)) $LAB/conf.log | grep -v HISTCONTROL | tr '\n' '|')"; }

echo "== E1: before any change"; show
echo "== E2: the files change (colors.conf: selection_background #600000; kitty.conf: cursor #00ffff, font_size 20.0, LOBBY_ROLE=changed, background #333333), then kitten @ load-config"
printf 'foreground #bbbbbb\nselection_background #600000\n' > $C/colors.conf
sed -i 's/^cursor #00ff00/cursor #00ffff/; s/^font_size 12.0/font_size 20.0/; s/LOBBY_ROLE=main/LOBBY_ROLE=changed/; s/^background #111111/background #333333/' $C/kitty.conf
mark; kc $S load-config; echo "    load-config returned $?"; sleep 1
NEW=$(kc $S launch --type=tab --keep-focus); echo "$NEW" > $C/new-window.id; sleep 1.2
echo "    (window $NEW was opened after this reload; window 1 has been open since the start)"
show; printed
echo "    LOBBY_ROLE in the shells: window 1 $(shell_env "$(wpid 1)" LOBBY_ROLE); window $NEW $(shell_env "$(wpid $NEW)" LOBBY_ROLE)"
echo "== E3: another change (cursor #ff00ff), then SIGUSR1 to kitty"
sed -i 's/^cursor #00ffff/cursor #ff00ff/' $C/kitty.conf
mark; kill -USR1 $P; sleep 1.2; show; printed
echo "== E4: colors.conf is moved away, then load-config"
mv $C/colors.conf $C/colors.conf.away
mark; kc $S load-config; echo "    load-config returned $?"; sleep 1; show; printed
echo "== E5: kitty.conf is moved away as well, then load-config"
mv $C/kitty.conf $C/kitty.conf.away
mark; kc $S load-config; echo "    load-config returned $?"; sleep 1; show; printed
echo "== E6: both files are put back, then load-config"
mv $C/kitty.conf.away $C/kitty.conf; mv $C/colors.conf.away $C/colors.conf
mark; kc $S load-config; echo "    load-config returned $?"; sleep 1; show; printed
