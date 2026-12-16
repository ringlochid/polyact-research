#!/bin/bash
# C1: the configuration put together from several files, as kitty has it at the start. Writes the files as the
# question gives them, with the correction of the interjection (the include of colors.conf is the first line).
# Leaves the kitty running for C2 and C3.
. "$(dirname "$0")/lib.sh"
C=/tmp/lobbyconf; S=$C/control.sock
mkdir -p $C/extra
cat > $C/kitty.conf <<'EOF'
include colors.conf
foreground #aaaaaa
include site.conf
globinclude extra/*.conf
cursor #00ff00
background #111111
url_color #3366cc  # links, see the style guide
font_size 12.0
env LOBBY_ROLE=main
nosuchoption 1
EOF
printf 'foreground #bbbbbb\nselection_background #400000\n' > $C/colors.conf
printf 'cursor #ff0000\nselection_foreground #000010\n' > $C/extra/10-a.conf
printf 'cursor #0000ff\nselection_foreground #000020\n' > $C/extra/20-b.conf
xup 1
colors() { kc $S get-colors --match id:$1 | grep -E "^(foreground|background|cursor|selection_background|selection_foreground|url_color) " | tr -s ' ' | sed 's/^/    /'; }
cells() { kc $S ls | python3 -c '
import json, sys
for o in json.load(sys.stdin):
    for t in o["tabs"]:
        for w in t["windows"]:
            print("    window", w["id"], "title", repr(w["title"]), "columns", w["columns"], "lines", w["lines"], "LOBBY_ROLE given", w["env"].get("LOBBY_ROLE"), "| runs:", " ".join(w["cmdline"])[:60])'; }

echo "== E1: kitty is started from another directory (/) with the main file and -o background"
cd /
kstart conf 1 --config $C/kitty.conf -o background=#222222 --listen-on unix:$S -o allow_remote_control=yes
waitsock $S; P=$(cat $LAB/conf.pid); echo "$P" > $C/kitty.pid
echo "kitty: pid $P, $(alive $P)"
echo "what it printed at the start:"; grep -v HISTCONTROL $LAB/conf.log | sed 's/^/    /'
echo "== E2: the colours of its window (kitten @ get-colors)"
colors 1
echo "== E3: font size as cells, and the environment given to the window"
cells
echo "LOBBY_ROLE in the shell of the window: $(shell_env "$(pgrep -P $P | head -1)" LOBBY_ROLE)"
echo "== E5: the lines that are written once only, as written and as the running kitty has them"
echo "    in kitty.conf: $(grep -E '^(url_color|font_size|env) ' $C/kitty.conf | tr '
' ';')"
echo "    in colors.conf: $(grep selection_background $C/colors.conf)"
echo "    running: $(kc $S get-colors --match id:1 | grep -E '^(url_color|selection_background) ' | tr -s ' ' | tr '
' ';')"
echo "    what kitty printed at the start that names url_color: $(grep -c url_color $LAB/conf.log) line(s)"
echo "    the windows kitty has open:"; cells | sed 's/^/    /'
EW=$(kc $S ls | python3 -c 'import json,sys; print([w["id"] for o in json.load(sys.stdin) for t in o["tabs"] for w in t["windows"] if "show_error" in " ".join(w["cmdline"])][0])')
echo "    the text in window $EW:"; kc $S get-text --match id:$EW | grep -v '^$' | sed 's/^/        /'
printf 'url_color #3366cc
' > $C/plain-url.conf
kstart conf3 1 --config $C/plain-url.conf --listen-on unix:$C/control3.sock -o allow_remote_control=yes
waitsock $C/control3.sock; echo "    a kitty started with only the line 'url_color #3366cc', no comment: $(kc $C/control3.sock get-colors | grep -E '^url_color ' | tr -s ' ')"
endk "$(cat $LAB/conf3.pid)"; rm -f $C/plain-url.conf
echo "== E4: for comparison, a kitty started with the same files without -o background"
kstart conf2 1 --config $C/kitty.conf --listen-on unix:$C/control2.sock -o allow_remote_control=yes
waitsock $C/control2.sock; kc $C/control2.sock get-colors | grep -E "^background " | tr -s ' ' | sed 's/^/    /'
endk "$(cat $LAB/conf2.pid)"
