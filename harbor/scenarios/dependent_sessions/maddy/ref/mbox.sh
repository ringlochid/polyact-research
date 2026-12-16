#!/bin/bash
# Shared by the reference scripts of the mailbox chain (A1, A2, A3) and of B2. Run inside the task container as root.
#
# The mailbox instance is a second maddy, apart from the relay of the C chain: its lab is /tmp/lab/mbox, SMTP on
# 127.0.0.1:2545, IMAP on 127.0.0.1:2546, its state (the SQLite database all.db and the folder of message files) in
# /tmp/lab/mbox/state, its runtime directory /tmp/lab/mbox/run. maddyctl is built from the repository's source into
# /tmp/bin, outside the repository. A1 creates the instance; A2, A3 and B2 go on with what the one before left.
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
M=$LAB/mbox
CTL="/tmp/bin/maddyctl --config $M/maddy.conf"
STAFF_PLAIN="        destination staff.test {
            deliver_to &local_mailboxes
        }"

build_ctl() {
	[ -x /tmp/bin/maddyctl ] && return 0
	mkdir -p /tmp/bin $M
	(cd /app && go build -o /tmp/bin/maddyctl ./cmd/maddyctl) > $M/build.out 2>&1
	[ -x /tmp/bin/maddyctl ] || { echo "maddyctl was not built:"; tail -3 $M/build.out; }
}
# mbox_conf [lines for the sql block] [the block for staff.test]: the instance's configuration.
mbox_conf() {
	cat > $M/maddy.conf <<EOF
state $M/state
runtime $M/run
hostname mx.lab.test
tls off
debug yes

sql local_mailboxes local_authdb {
    driver sqlite3
    dsn all.db
${1:+$1
}}

smtp tcp://127.0.0.1:2545 {
    default_source {
${2:-$STAFF_PLAIN}
        default_destination {
            reject 550 5.1.1 "User not local"
        }
    }
}

imap tcp://127.0.0.1:2546 {
    auth &local_authdb
    storage &local_mailboxes
}
EOF
}
mbox_alive() { local pid; pid=$(cat $M/maddy.pid 2> /dev/null); [ -n "$pid" ] && kill -0 "$pid" 2> /dev/null && ! grep -q '^State:[[:space:]]*Z' "/proc/$pid/status" 2> /dev/null; }
mbox_start() {
	nohup /app/maddy -config $M/maddy.conf >> $M/maddy.log 2>&1 &
	echo $! > $M/maddy.pid
	disown
	sleep 2
	if mbox_alive; then echo "maddy is running"; else echo "maddy did not start:"; tail -2 $M/maddy.log | cut -c1-300; fi
}
# mbox_stop <signal>: sends the signal and waits until the process is gone.
mbox_stop() {
	kill "-$1" "$(cat $M/maddy.pid)" 2> /dev/null
	while mbox_alive; do sleep 0.2; done
	echo "maddy is gone (SIG$1)"
}
# msend <rcpt>[,<rcpt>...] <subject>: one message from x@out.test; prints the reply to every RCPT TO and to the data.
msend() {
	echo "-- message '$2' for $1:"
	python3 "$SRC/lab/client.py" --port 2545 "MSG x@out.test $1 $2" 2>&1 | grep -E 'RCPT|^ *[0-9.]+s? +DATA|\.$|queued|^[^ ]* *[0-9.]+ +[245][0-9][0-9]' | sed -E 's/^ *[0-9]+\.[0-9]+s? +//' | cut -c1-200
}
imapc() { python3 "$SRC/lab/imapc.py" --port 2546 "$@" 2>&1; }
# box <account> [mailbox]: the messages of a mailbox as a client sees them.
box() { echo "-- $1, ${2:-INBOX}:"; imapc "$1@staff.test" "pw-$1" msgs "${2:-INBOX}"; }
nfiles() { ls "${1:-$M/state/messages}" 2> /dev/null | wc -l; }
account() { $CTL users create --cfg-block local_authdb -p "pw-$1" "$1@staff.test" && echo "account $1@staff.test created"; }
# watch <account> <seconds>: a client that keeps the account's INBOX open; its lines go to $M/watch.out.
watch() { imapc "$1@staff.test" "pw-$1" watch INBOX "$2" > $M/watch.out 2>&1 & WATCH=$!; sleep 1.5; }
# watched [brief]: waits for that client to end and prints what it got; with "brief", without the list of UIDs it
# asked for at the end. Call it in the script's own shell, not in a pipeline (it waits for a child).
watched() {
	wait $WATCH
	echo "-- what the connected client got:"
	grep -v 'CAPABILITY\|PERMANENTFLAGS\|\* FLAGS\|UNSEEN\|LOGIN\|UIDNEXT\|UIDVALIDITY\| RECENT' $M/watch.out | sed -E 's/^[0-9:]+ //' | { if [ "${1:-}" = brief ]; then grep -v ' FETCH (UID'; else cat; fi; }
}
# starts <file>: the first four bytes of a file, and its first characters when it is text.
starts() { printf '%s' "$(head -c 4 "$1" | od -An -tx1 | tr -s ' ')"; head -c 1 "$1" | grep -q '[A-Za-z]' && printf '  (text: %s)' "$(head -c 28 "$1" | head -1)"; echo; }
# told: how often the connected client was told of a change, counted from its lines.
told() { echo "the connected client was told: $(($(grep -c ' EXISTS' $M/watch.out) - 1)) times EXISTS after it had opened the mailbox, $(grep -c ' EXPUNGE' $M/watch.out) times EXPUNGE"; }
pipe_errors() { grep -c "failed to initialize updates pipe" $M/maddy.log; }
