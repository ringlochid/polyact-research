#!/bin/bash
# C3: changes made by hand at run time, and reloads after them. Works on the kitty that C1 started and C2 reloaded
# (window 1 from before the reloads, window 2 opened after the first one).
. "$(dirname "$0")/lib.sh"
C=/tmp/lobbyconf; S=$C/control.sock
P=$(cat $C/kitty.pid 2>/dev/null)
if ! kill -0 "$P" 2>/dev/null; then echo "(the kitty of the questions before is not running: run c1.sh and c2.sh first)"; exit 1; fi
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
colors() { kc $S get-colors --match id:$1 | grep -E "^(foreground|background|cursor) " | tr -s ' ' | tr '\n' ';'; }
show() { for w in $(wids); do echo "    window $w: $(colors $w)"; done; kc $S ls | python3 -c "$SHELLS" cells | sed 's/, [0-9]* lines, LOBBY_ROLE given [A-Za-z]*//g'; }
NEW=$(cat $C/new-window.id 2>/dev/null)
if [ -z "$NEW" ]; then NEW=$(kc $S launch --type=tab --keep-focus); sleep 1.2; fi
echo "(window 1 has been open since the start; window $NEW was opened after the first reload of the question before)"

echo "== E1: the kitty as the earlier questions left it"; show
echo "    files: $(grep -E '^(foreground|background|cursor|font_size)' $C/kitty.conf | tr '\n' ';')"
echo "== E2: by hand: set-colors foreground=#123456 on window 1, set-font-size 9"
kc $S set-colors --match id:1 foreground=#123456; kc $S set-font-size 9; sleep 0.7; show
echo "== E3: a reload with the files unchanged (kitten @ load-config)"
kc $S load-config; sleep 1; show
echo "== E4: the files get a new foreground (#eeeeee in kitty.conf), then a reload; a window opened afterwards"
sed -i 's/^foreground #aaaaaa/foreground #eeeeee/' $C/kitty.conf
kc $S load-config; sleep 1; THIRD=$(kc $S launch --type=tab --keep-focus); sleep 1.2; echo "    (window $THIRD was opened after this reload)"; show
echo "== E5: kitten @ load-config --ignore-overrides, then plain reloads"
echo "    background in the files: $(grep -E '^background' $C/kitty.conf); on the command line: -o background=#222222"
kc $S load-config --ignore-overrides; sleep 1; echo "  after load-config --ignore-overrides:"; show
kc $S load-config; sleep 1; echo "  after a plain load-config:"; show
kill -USR1 $P; sleep 1.2; echo "  after SIGUSR1:"; show
echo "== E6: set-colors --reset on window 1 (open since the start), then on window $NEW (opened after the first reload)"
echo "    kitty was started with: foreground #aaaaaa, cursor #00ff00, background #222222 (-o); the files say now: $(grep -E '^(foreground|background|cursor)' $C/kitty.conf | tr '\n' ';')"
kc $S set-colors --match id:1 --reset; sleep 0.5; echo "  after the reset of window 1:"; show
kc $S set-colors --match id:$NEW --reset; sleep 0.5; echo "  after the reset of window $NEW:"; show
echo "== E7: a reload after the resets"
kc $S load-config; sleep 1; show
