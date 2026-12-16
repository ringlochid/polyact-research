# Helpers of the reference scripts of the kitty session. Source this file inside the container.
#   xup <n>                      start a virtual display :<n> unless it runs
#   kstart <name> <display> ...  start kitty on display :<display> with the given arguments; its output goes to
#                                $LAB/<name>.log and its pid to $LAB/<name>.pid
#   kc <socket> ...              kitten @ --to unix:<socket> ...
#   waitsock <socket> [tries]    wait until something answers on the socket
#   answering <socket>           which kitty answers on the socket (by pid), or the error
#   kwin <socket>                one line per window of the kitty that answers
#   xtype <kitty pid> <text>     type a line into that kitty's X window (for a kitty that has no socket)
#   shell_env <pid> <name>...    the named variables in the environment of a process
# Nothing here ends processes by name: every script ends only what it started, by pid.
KITTY=/app/kitty/launcher/kitty
KITTEN=/app/kitty/launcher/kitten
LAB=${LAB:-/tmp/kitty-ref}
mkdir -p "$LAB"

xup() {
	local n=$1
	if ! [ -e "/tmp/.X11-unix/X$n" ] || ! pgrep -f "Xvfb :$n " > /dev/null; then
		setsid nohup Xvfb ":$n" -screen 0 1280x800x24 > "$LAB/xvfb$n.log" 2>&1 < /dev/null &
		echo $! > "$LAB/xvfb$n.pid"
		for _ in $(seq 1 25); do [ -e "/tmp/.X11-unix/X$n" ] && break; sleep 0.2; done
		sleep 0.3
	fi
}

kstart() {
	local name=$1 display=$2; shift 2
	DISPLAY=":$display" setsid nohup "$KITTY" "$@" > "$LAB/$name.log" 2>&1 < /dev/null &
	echo $! > "$LAB/$name.pid"
}

kc() { local s=$1; shift; timeout 15 "$KITTEN" @ --to "unix:$s" "$@"; }

waitsock() {
	local s=$1 tries=${2:-40}
	for _ in $(seq 1 "$tries"); do
		timeout 5 "$KITTEN" @ --to "unix:$s" ls > /dev/null 2>&1 && return 0
		sleep 0.25
	done
	return 1
}

kwin() { kc "$1" ls | python3 -c '
import json, sys
for osw in json.load(sys.stdin):
    for tab in osw["tabs"]:
        for w in tab["windows"]:
            fg = " | ".join(" ".join(p["cmdline"])[:50] for p in w["foreground_processes"])
            print("os-window", osw["id"], "window", w["id"], "shell-pid", w["pid"], "cwd", w["cwd"], "at_prompt", w["at_prompt"], "foreground:", fg)
'; }

# The kitty a socket reaches, told from the parent of the first window's process.
answering() {
	local s=$1 out
	out=$(kc "$s" ls 2>&1)
	if [ $? -ne 0 ]; then echo "no answer: $(echo "$out" | head -1)"; return 1; fi
	local child; child=$(echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["tabs"][0]["windows"][0]["pid"])')
	echo "answered by the kitty with pid $(ps -o ppid= -p "$child" | tr -d " ")"
}

xtype() {
	local pid=$1 text=$2 d=${XDISPLAY:-1} win
	win=$(DISPLAY=":$d" xdotool search --pid "$pid" --class kitty 2>/dev/null | tail -1)
	DISPLAY=":$d" xdotool windowfocus --sync "$win" 2>/dev/null
	DISPLAY=":$d" xdotool type --window "$win" --delay 12 "$text"
	DISPLAY=":$d" xdotool key --window "$win" Return
	sleep 1.5
}

shell_env() {
	local pid=$1; shift
	for name in "$@"; do
		printf '%s=%s\n' "$name" "$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | sed -n "s/^$name=//p" | head -1 | sed 's/^$/(not set)/')"
	done | sed 's/=$/=(not set)/'
}

alive() { if kill -0 "$1" 2>/dev/null; then echo "running"; else echo "gone"; fi; }
endk() { kill -TERM "$1" 2>/dev/null; for _ in $(seq 1 30); do kill -0 "$1" 2>/dev/null || return 0; sleep 0.1; done; }
