#!/bin/bash
# Reference for I1: an aliases file that a deploy job copies over while maddy runs. Its own lab, /tmp/lab/i1, with
# maddy on 2535 and a next server on 2536; nothing of the other questions is used. About 75 seconds, of which four
# waits of 16 s for maddy's check of the file (every 15 s).
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/i1.txt") 2>&1
D=$LAB/i1
rm -rf $D; mkdir -p $D/repo
nohup python3 "$SRC/lab/downstream.py" 2536 $D/down > $D/down.out 2>&1 &
disown
cat > $D/maddy.conf <<EOF
state $D/state
runtime $D/run
hostname mx2.lab.test
tls off
debug yes

smtp tcp://127.0.0.1:2535 {
    modify {
        alias_file $D/aliases
    }
    default_source {
        default_destination {
            deliver_to smtp_downstream tcp://127.0.0.1:2536 {
                attempt_starttls no
            }
        }
    }
}
EOF
i1_start() {
	nohup /app/maddy -config $D/maddy.conf >> $D/maddy.log 2>&1 &
	echo $! > $D/maddy.pid
	disown
	sleep 2
}
i1_alive() { kill -0 "$(cat $D/maddy.pid)" 2> /dev/null && ! grep -q '^State:[[:space:]]*Z' "/proc/$(cat $D/maddy.pid)/status" 2> /dev/null; }
# goes <address>: sends a message for the address and prints who the next server was given as its recipient.
goes() {
	python3 "$SRC/lab/client.py" --port 2535 --quiet "MSG $ALICE $1" > $D/client.out 2>&1
	sleep 0.3
	echo "$(now) mail for $1 was handed on for: $(grep '"stored"' $D/down/log.jsonl | tail -1 | python3 -c "import json,sys; print(','.join(json.loads(sys.stdin.read())['rcpts']))")"
}
mtime() { date -u -d "@$(stat -c %Y "$1")" +%H:%M:%S; }
COPY="cp -p"; command -v rsync > /dev/null && COPY="rsync -a"

section "I1.E0 the configuration and the first aliases file"
cat $D/maddy.conf | sed -n '/^smtp/,$p'
printf 'info@a.test: alice@a.test\n' > $D/aliases
cat $D/aliases
i1_start
echo "$(now) maddy started"

section "I1.E1 an alias from the file is in effect"
goes info@a.test

section "I1.E2 a line is added to the file in place"
printf 'sales@a.test: bob@a.test\n' >> $D/aliases
echo "$(now) line added; the file's modification time is $(mtime $D/aliases)"
goes sales@a.test
sleep 16
goes sales@a.test
grep "alias" $D/maddy.log | grep -v "^\[debug\]" | tail -1

section "I1.E3 a new version is copied over the file with '$COPY'; the copy in the repository was last modified 40 s ago, before maddy's last reload"
cp $D/aliases $D/repo/aliases; printf 'jobs@a.test: carol@a.test\n' >> $D/repo/aliases
touch -d "40 seconds ago" $D/repo/aliases
$COPY $D/repo/aliases $D/aliases
echo "$(now) copied; the file's modification time is $(mtime $D/aliases); its last line: $(tail -1 $D/aliases)"
sleep 16
goes jobs@a.test
sleep 16
goes jobs@a.test
echo "reloads logged so far: $(grep -c "alias files changed, reloading" $D/maddy.log)"
touch $D/aliases; echo "$(now) touch: the file's modification time is now $(mtime $D/aliases)"
sleep 16
goes jobs@a.test
echo "reloads logged so far: $(grep -c "alias files changed, reloading" $D/maddy.log)"

section "I1.E4 a version with a line maddy cannot read (two addresses after the colon) and one more good line"
printf 'team@a.test: alice@a.test, bob@a.test\nnews@a.test: dave@a.test\n' >> $D/aliases
echo "$(now) written; the file:"; cat $D/aliases
sleep 16
goes news@a.test
goes info@a.test
grep -v "^\[debug\]" $D/maddy.log | grep -i "alias\|multiple" | tail -2
sleep 15
echo "log lines about the unreadable line so far: $(grep -c "multiple addresses are not supported yet" $D/maddy.log)"
echo "-- maddy is restarted with that file:"
kill -9 "$(cat $D/maddy.pid)"; sleep 0.5
i1_start
if i1_alive; then echo "maddy is running"; else echo "maddy did not start; the end of its log:"; tail -2 $D/maddy.log | cut -c1-240; fi
python3 "$SRC/lab/client.py" --port 2535 --quiet "MSG $ALICE info@a.test" 2>&1 | tail -1 | cut -c1-90

section "I1.E5 where the code decides (internal/modify/alias_file.go)"
grep -n "reloadInterval = \|latestStamp.After(m.aliasesStamp)\|m.aliasesStamp = time.Now()\|goto dontreplace\|multiple addresses are not supported yet" /app/internal/modify/alias_file.go

section "I1 done"
now
pkill -f "downstream.py 2536"
