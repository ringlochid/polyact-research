#!/bin/bash
# Reference for C2: maddy or the next server going away at a bad moment. Uses the lab C1 started. About a minute
# and a half, most of it the waits of 10 to 15 seconds after each restart.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/c2.txt") 2>&1
servers
conf
MAIN='{"rcpt": {"nobody@a.test": "550 5.1.1 No such user here", "busy@a.test": "451 4.3.0 Mailbox busy, try again later"}}'
rule main "$MAIN"
maddy_start

section "C2.E1 maddy killed (SIGKILL) while a delivery is under way: the next server has the message, its reply is held back"
rule main '{"data_delay": 40}'
S=$(stored main); L=$(log_lines main)
send $ALICE ok@a.test "e1"; ID=$(id_of); sleep 2
echo "$(now) before the kill: stored by the next server: $(($(stored main) - S)); in the queue: $(queued outq)"; record outq "$ID" | head -1
maddy_stop KILL; echo "$(now) maddy killed"
rule main "$MAIN"
maddy_start keep; echo "$(now) maddy started again"
grep "loaded .* saved queue entries\|will try to deliver" $LAB/maddy.log | tail -2 | cut -c1-200
sleep 13
echo "$(now) 13 s after the start: stored by the next server: $(($(stored main) - S))"
arrivals main "$L"
qlog "$ID"
A=$(ls -t $LAB/main/msg-*.eml | sed -n 2p); B=$(ls -t $LAB/main/msg-*.eml | sed -n 1p)
echo "md5 of the two copies: $(md5sum < "$A" | cut -d' ' -f1) $(md5sum < "$B" | cut -d' ' -f1)"; cmp "$A" "$B" && echo "the two copies are identical"
cat "$B"

section "C2.E2 maddy killed while a message waits for its retry"
send $ALICE busy@a.test "e2"; sleep 1.5; ID=$(id_of)
qlog "$ID"; record outq "$ID" | head -1
maddy_stop KILL; echo "$(now) maddy killed"; sleep 3
maddy_start keep; echo "$(now) maddy started again"
grep "will try to deliver (msg ID = $ID)" $LAB/maddy.log | tail -1 | cut -c1-200
sleep 12
echo "$(now) 12 s after the start: attempts logged for the message since the start: $(awk '/loaded .* saved queue entries/ {n = 0; next} /delivery attempt #/ && /'"$ID"'/ {n++} END {print n + 0}' $LAB/maddy.log)"
record outq "$ID" | head -1

section "C2.E3 the next server takes a message and the connection closes before its reply"
rule main '{"close_after_data": true}'
S=$(stored main); B=$(stored sink); send $ALICE ok@a.test "e3"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "stored by the next server: $(($(stored main) - S)); new bounces: $(($(stored sink) - B)); in the queue: $(ls $LAB/state/outq | grep -c "$ID.meta")"; record outq "$ID" | head -1
rule main "$MAIN"

section "C2.E4 SIGTERM while a delivery is under way (the next server holds its reply for 8 s)"
rule main '{"data_delay": 8}'
S=$(stored main); send $ALICE ok@a.test "e4"; ID=$(id_of); sleep 1
T=$(date +%s.%N); kill -TERM "$(maddy_pid)"; echo "$(now) SIGTERM sent"
sleep 1
client --quiet "NOOP" > $LAB/probe.out 2>&1; echo "a new connection 1 s later: $(tail -1 $LAB/probe.out | cut -c1-80)"
if alive; then echo "maddy is still running 1 s after SIGTERM"; fi
while alive; do sleep 0.2; done
echo "maddy exited $(python3 -c "import time; print('%.1f' % (time.time() - $T))") s after SIGTERM"
qlog "$ID"; echo "stored by the next server: $(($(stored main) - S))"
tail -3 $LAB/maddy.log | cut -c1-140
rule main "$MAIN"

section "C2.E5 SIGTERM while the next server does not answer (its process is stopped with SIGSTOP)"
maddy_start keep
kill -STOP "$(cat $LAB/main.pid)"
S=$(stored main); send $ALICE ok@a.test "e5"; ID=$(id_of); sleep 1
kill -TERM "$(maddy_pid)"; echo "$(now) SIGTERM sent"
sleep 15
if alive; then echo "$(now) maddy is still running 15 s after SIGTERM"; else echo "maddy exited"; fi
client --quiet "NOOP" > $LAB/probe.out 2>&1; echo "a new connection: $(tail -1 $LAB/probe.out | cut -c1-80)"
maddy_stop KILL; echo "$(now) maddy killed"
kill -CONT "$(cat $LAB/main.pid)"
maddy_start keep; echo "$(now) maddy started again"
sleep 12
qlog "$ID"; echo "stored by the next server: $(($(stored main) - S))"

# age <queue> <message id>: sets the record's LastAttempt to the year 2000, so that the next attempt is due at once
# (the retry delays are a quarter of an hour and more).
age() {
	python3 - "$LAB/state/$1/$2.meta" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1]))
m["LastAttempt"] = "2000-01-01T00:00:00Z"
json.dump(m, open(sys.argv[1], "w"))
EOF
}

section "C2.E7 SIGTERM while a delivery is under way, and maddy started again before the first instance has exited"
conf; rule main '{"data_delay": 25}'; maddy_start
S=$(stored main); L=$(log_lines main)
send $ALICE ok@a.test "e7"; ID=$(id_of); sleep 1
OLD=$(maddy_pid); kill -TERM "$OLD"; echo "$(now) SIGTERM sent to the first instance"
sleep 1
rule main "$MAIN"
nohup /app/maddy -config $LAB/maddy.conf >> $LAB/maddy2.log 2>&1 &
NEW=$!; disown; sleep 2
first() { kill -0 $OLD 2> /dev/null && ! grep -q '^State:[[:space:]]*Z' /proc/$OLD/status && echo "still running" || echo "gone"; }
echo "$(now) second instance: $(kill -0 $NEW 2> /dev/null && echo running || echo not running); first instance: $(first)"
grep -v '^\[debug\]' $LAB/maddy2.log | grep "loaded\|listening" | cut -c1-160
sleep 13
echo "$(now) reached the next server: $(($(stored main) - S))"; arrivals main "$L"
echo "-- the second instance's log:"; grep "$ID" $LAB/maddy2.log | grep -v debug | grep "queue" | cut -c1-200
sleep 12
echo "$(now) first instance: $(first)"
echo "-- the first instance's log:"; grep "$ID" $LAB/maddy.log | grep -v debug | grep "queue" | cut -c1-200
kill -9 $NEW 2> /dev/null; echo $NEW > $LAB/maddy.pid; rm -f $LAB/maddy2.log

section "C2.E8 a message waits for its retry after one attempt; max_tries is lowered to 0 and maddy restarted; the record's last attempt is set back so that the retry is due"
rule main "$MAIN"; conf; maddy_start
send $ALICE busy@a.test "e8"; sleep 1.5; ID=$(id_of)
qlog "$ID"; record outq "$ID" | head -1
maddy_stop TERM
sed -i 's/^queue outq {/queue outq {\n    max_tries 0/' $LAB/maddy.conf
sed -n '/^queue outq/,/target/p' $LAB/maddy.conf
age outq "$ID"
B=$(stored sink); maddy_start keep; sleep 12
echo "-- after the restart with max_tries 0:"; qlog "$ID" | tail -2; record outq "$ID" | head -1
echo "new bounces: $(($(stored sink) - B)); still in the queue: $(ls $LAB/state/outq | grep -c "$ID.meta")"
echo "-- once more the same way:"
maddy_stop TERM; age outq "$ID"; maddy_start keep; sleep 12
qlog "$ID" | tail -1; record outq "$ID" | head -1
echo "-- for comparison, a new message under max_tries 0:"
send $ALICE busy@a.test "e8 new"; sleep 1.5; ID2=$(id_of); qlog "$ID2"; echo "in the queue: $(ls $LAB/state/outq | grep -c "$ID2.meta"); bounces for it: 0"
grep -n "meta.TriesCount == q.maxTries" /app/internal/target/queue/queue.go

section "C2.E9 a message waits for its retry; the queue block is renamed from outq to outbound and maddy restarted (the retry is made due as before)"
conf; maddy_start
send $ALICE busy@a.test "e9"; sleep 1.5; ID=$(id_of)
maddy_stop TERM
sed -i 's/queue outq {/queue outbound {/; s/deliver_to &outq/deliver_to \&outbound/' $LAB/maddy.conf
age outq "$ID"
: > $LAB/maddy.log.after; cp $LAB/maddy.log $LAB/maddy.log.before
maddy_start keep; sleep 12
echo "log lines since the restart that mention the message or loaded queue entries: $(tail -n +$(($(wc -l < $LAB/maddy.log.before) + 1)) $LAB/maddy.log | grep -c "$ID\|loaded .* saved queue entries")"
echo "records in state/outq: $(ls $LAB/state/outq | grep -c meta); records in state/outbound: $(ls $LAB/state/outbound 2> /dev/null | grep -c meta)"
send $ALICE ok@a.test "e9 new" > /dev/null; sleep 1; echo "a new message through the renamed queue: $(qlog "$(id_of)" | tail -1 | cut -c1-80)"
grep -n "q.location = filepath.Join(config.StateDirectory, q.name)" /app/internal/target/queue/queue.go

section "C2.E6 where the code decides (internal/target/queue/queue.go)"
grep -n "postInitDelay:\|time.Until(nextTryTime) < q.postInitDelay\|meta.TriesCount++\|q.deliveryWg.Wait()" /app/internal/target/queue/queue.go

section "C2 done"
now
