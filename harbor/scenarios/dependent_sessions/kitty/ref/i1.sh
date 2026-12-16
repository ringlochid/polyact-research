#!/bin/bash
# I1: which environment the program in a window opened with `kitten @ launch` gets. A kitty, a socket, a
# configuration and a directory of its own; nothing of the other questions is used.
. "$(dirname "$0")/lib.sh"
D=/tmp/envtest; S=$D/kitty.sock
mkdir -p $D; cd $D
printf 'env FROM_CONF=conf\nenv SHARED=conf\n' > $D/kitty.conf
xup 1
FROM_START=start SHARED=start OLD=$'M\xfcller' kstart envk 1 --config $D/kitty.conf --listen-on unix:$S -o allow_remote_control=yes
waitsock $S; P=$(cat $LAB/envk.pid)
VARS='^(FROM_START|FROM_CONF|LATER|BUTTON|SHARED)='
# What the program in the new window sees: it writes the variables of interest to a file and ends.
show() { sleep 1.3; if [ -s $D/out.$1 ]; then tr '\n' ' ' < $D/out.$1; echo; else echo "(none of the five variables is set)"; fi; }
prog() { echo "sh -c 'env | grep -E \"$VARS\" | sort > $D/out.$1; sleep 1'"; }
# The button: a script with an environment of its own that calls kitten @ launch on the socket.
button() { local n=$1; shift; BUTTON=button SHARED=button timeout 15 "$KITTEN" @ --to unix:$S launch --type=tab --keep-focus "$@" sh -c "env | grep -E \"$VARS\" | sort > $D/out.$n; sleep 1" > /dev/null; show $n; }

echo "== E1: how things were started"
echo "kitty was started with FROM_START=start SHARED=start (and the Latin-1 OLD of E7) in its environment; kitty.conf has:"; sed 's/^/    /' $D/kitty.conf
echo "the shell of the first window sees: $(shell_env "$(pgrep -P $P | head -1)" FROM_START FROM_CONF SHARED | tr '\n' ' ')"
kc $S send-text --match id:1 'export LATER=later SHARED=later\r'; sleep 0.6
echo "then, typed in that shell: export LATER=later SHARED=later"
echo "the button's own environment has BUTTON=button SHARED=button"

echo "== E2: the button, user at the prompt"
printf '   launch                          -> '; button 1
printf '   launch --copy-env               -> '; button 2 --copy-env
printf '   launch --env SHARED=flag        -> '; button 3 --env SHARED=flag
printf '   launch --copy-env --env SHARED=flag -> '; button 4 --copy-env --env SHARED=flag

echo "== E3: the button, while a program started after the export runs in the user's window (sleep 600)"
kc $S send-text --match id:1 'sleep 600\r'; sleep 0.8
printf '   launch                          -> '; button 5
printf '   launch --copy-env               -> '; button 6 --copy-env
kc $S send-text --match id:1 '\x03'; sleep 0.5

echo "== E4: the same commands typed in the user's own shell (kitten @ launch run inside the window)"
kc $S send-text --match id:1 "kitten @ launch --type=tab --keep-focus $(prog 7)\\r"; printf '   launch                          -> '; show 7
kc $S send-text --match id:1 "kitten @ launch --type=tab --keep-focus --copy-env $(prog 8)\\r"; printf '   launch --copy-env               -> '; show 8

kc $S send-text --match id:1 "kitten @ launch --type=tab --keep-focus sh -c 'env | sort > $D/full.plain; sleep 1'\r"; sleep 2
kc $S send-text --match id:1 "kitten @ launch --type=tab --keep-focus --copy-env sh -c 'env | sort > $D/full.copy; sleep 1'\r"; sleep 2
echo "   the whole environment of the two, typed launch and typed launch --copy-env: lines only in one of them (KITTY_WINDOW_ID and WINDOWID left out): $(diff $D/full.plain $D/full.copy | grep '^[<>]' | grep -v -E 'KITTY_WINDOW_ID|WINDOWID' | sort | tr '\n' ';')"

echo "== E6: the rest of the environment, with and without --copy-env (the button's PATH is /usr/bin:/bin, its HOME /tmp/envtest/home)"
W='^(PATH|HOME|TERM|KITTY_WINDOW_ID|KITTY_LISTEN_ON)='
mkdir -p $D/home
btn() { local n=$1; shift; env -i BUTTON=button PATH=/usr/bin:/bin HOME=$D/home TERM=dumb KITTY_WINDOW_ID=77 timeout 15 "$KITTEN" @ --to unix:$S launch --type=tab --keep-focus "$@" sh -c "env | grep -E \"$W\" | sort > $D/rest.$n; (command -v kitten || echo 'kitten: not found on PATH') >> $D/rest.$n; sleep 1" > /dev/null; sleep 1.3; sed 's/^/      /' $D/rest.$n; }
echo "   launch:"; btn 1
echo "   launch --copy-env:"; btn 2 --copy-env
echo "== E5: what kitty itself gives every window (first window and a launched one)"
echo "   first window:    $(shell_env "$(pgrep -P $P | head -1)" KITTY_WINDOW_ID KITTY_PID TERM | tr '\n' ' ')"
kc $S launch --type=tab --keep-focus sh -c "env | grep -E '^(KITTY_WINDOW_ID|KITTY_PID|TERM)=' | sort > $D/out.9; sleep 1" > /dev/null; sleep 1.3
echo "   launched window: $(tr '\n' ' ' < $D/out.9) (kitty's pid is $P)"

echo "== E7: a Latin-1 value (M, the byte 0xfc, ller), byte by byte (od -c)"
bytes() { sleep 1.3; cat $D/lat.$1 2>/dev/null || echo "(nothing written)"; }
lat() { echo "sh -c 'printf %s \"\$OLD\" | od -An -c > $D/lat.$1; sleep 1'"; }
echo "   in kitty's own environment (kitty was started with OLD=\$'M\\xfcller'): $(tr '\0' '\n' < /proc/$P/environ | grep '^OLD=' | od -An -c | head -1)"
echo "   in the first window's shell:  $(tr '\0' '\n' < /proc/$(pgrep -P $P | head -1)/environ | grep '^OLD=' | od -An -c | head -1)"
kc $S launch --type=tab --keep-focus sh -c "printf %s \"\$OLD\" | od -An -c > $D/lat.1; sleep 1" > /dev/null
echo "   a plain launch, the program sees: $(bytes 1)"
OLD=$'M\xfcller' timeout 15 "$KITTEN" @ --to unix:$S launch --type=tab --keep-focus --copy-env sh -c "printf %s \"\$OLD\" | od -An -c > $D/lat.2; sleep 1" > /dev/null
echo "   the button, its own OLD=\$'M\\xfcller', launch --copy-env: $(bytes 2)"
timeout 15 "$KITTEN" @ --to unix:$S launch --type=tab --keep-focus --env "OLD=$(printf 'M\xfcller')" sh -c "printf %s \"\$OLD\" | od -An -c > $D/lat.3; sleep 1" > /dev/null
echo "   the button, launch --env OLD=<the Latin-1 value>: $(bytes 3)"
printf '%s\r' "export OLD=\$'M\\xfcller'; printf %s \"\$OLD\" | od -An -c > $D/lat.shell" | kc $S send-text --match id:1 --stdin; sleep 0.8
echo "   typed in the user's shell: export OLD=\$'M\\xfcller'; the shell holds: $(cat $D/lat.shell)"
printf '%s\r' "kitten @ launch --type=tab --keep-focus --copy-env $(lat 4)" | kc $S send-text --match id:1 --stdin
echo "   typed there: kitten @ launch --copy-env ..., the program sees: $(bytes 4)"
endk $P
