#!/bin/bash
# Shared by the reference scripts of the A chain (the dnsbl check), the B chain (the SMTP rate limit) and the two
# unrelated questions. Run inside the task container as root. Their lab is /tmp/lab2, apart from the C chain's
# /tmp/lab: a stand-in DNS server on port 53 (the container's resolver is pointed at it), a downstream SMTP server
# on 2536, and maddy on 2535. Evidence goes to /tmp/lab/evidence/<task>.txt like the C chain's.
set -u
SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
X=/tmp/lab2
EVIDENCE=/tmp/lab/evidence
mkdir -p $X "$EVIDENCE"

now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
section() { printf '\n===== %s =====\n' "$*"; }

# servers: the DNS stand-in and the downstream server, started once for all the scripts.
servers() {
	if ! kill -0 "$(cat $X/dns.pid 2> /dev/null)" 2> /dev/null; then
		[ -f $X/resolv.conf.original ] || cp /etc/resolv.conf $X/resolv.conf.original
		echo "nameserver 127.0.0.1" > /etc/resolv.conf
		[ -f $X/dns.json ] || echo '{"names": {}}' > $X/dns.json
		nohup python3 "$SRC/lab/dns.py" 53 $X/dns $X/dns.json > $X/dns.out 2>&1 &
		echo $! > $X/dns.pid
		disown
	fi
	if ! kill -0 "$(cat $X/down.pid 2> /dev/null)" 2> /dev/null; then
		nohup python3 "$SRC/lab/downstream.py" 2536 $X/down > $X/down.out 2>&1 &
		echo $! > $X/down.pid
		disown
	fi
	sleep 1
}
dns_rules() { echo "$1" > $X/dns.json; }

# smtp_conf <lines inside the smtp block, before the routing> [debug: yes or no]
smtp_conf() {
	cat > $X/maddy.conf <<EOF
state $X/state
runtime $X/run
hostname mx.lab.test
tls off
debug ${2:-yes}
smtp tcp://127.0.0.1:2535 {
$1
    default_source {
        default_destination {
            deliver_to smtp_downstream tcp://127.0.0.1:2536 {
                attempt_starttls no
            }
        }
    }
}
EOF
}
# smtp_start: maddy with the configuration last written; its log starts empty.
smtp_start() {
	local pid
	pid=$(cat $X/maddy.pid 2> /dev/null)
	if [ -n "$pid" ]; then
		kill -9 "$pid" 2> /dev/null
		while [ -d "/proc/$pid" ] && ! grep -q '^State:[[:space:]]*Z' "/proc/$pid/status" 2> /dev/null; do sleep 0.2; done
	fi
	: > $X/maddy.log
	nohup /app/maddy -config $X/maddy.conf >> $X/maddy.log 2>&1 &
	echo $! > $X/maddy.pid
	disown
	sleep 2
}
running() { kill -0 "$(cat $X/maddy.pid)" 2> /dev/null && ! grep -q '^State:[[:space:]]*Z' "/proc/$(cat $X/maddy.pid)/status" 2> /dev/null; }

# mail <source address> <ehlo name> <mail from>: one message; prints the reply to every step.
mail() { python3 "$SRC/lab/mail.py" 2535 "$2" "$3" rcpt@a.test "$1" | sed 's/^connect: [^|]*| //'; }
burst() { python3 "$SRC/lab/burst.py" 2535 "$@"; }
# checks [n]: the last lines of maddy's log about the dnsbl check, without the lists' start-up tests.
checks() { grep -i "dnsbl\|listed\|quarantin\|lookup" $X/maddy.log | grep -v "test record\|TLD\|initializing state\|new module" | tail -"${1:-4}"; }
plain() { grep -v '^\[debug\]' $X/maddy.log; }
delivered() { ls $X/down 2> /dev/null | grep -c '\.eml$'; }
