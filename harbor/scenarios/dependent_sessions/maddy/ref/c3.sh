#!/bin/bash
# Reference for C3: is a bounce always the same for the same failure. Uses the lab C1 started. About 40 seconds.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/c3.txt") 2>&1
servers
conf
rule main '{"rcpt": {"nobody@a.test": "550 5.1.1 No such user here", "nobody2@a.test": "550 5.1.1 No such user here"}}'
maddy_start

section "C3.E1 the same failing message twice: the delivery-status parts of the two bounces"
send $ALICE nobody@a.test "e1 first" > /dev/null; sleep 1.5; FIRST=$(last_bounce)
send $ALICE nobody@a.test "e1 second" > /dev/null; sleep 1.5; SECOND=$(last_bounce)
status_part "$FIRST"; echo "--"; status_part "$SECOND"
echo "-- lines of the two whole bounces that differ:"
diff <(tr -d '\r' < "$FIRST") <(tr -d '\r' < "$SECOND") | grep '^[<>]' | cut -c1-110

section "C3.E2 a bounce for a message maddy read back from disk: maddy is killed during the first attempt and started again"
rule main '{"rcpt": {"nobody@a.test": "550 5.1.1 No such user here"}, "data_delay": 40}'
send $ALICE nobody@a.test,ok@a.test "e2" > /dev/null; ID=$(id_of); sleep 2
maddy_stop KILL; echo "$(now) maddy killed"
rule main '{"rcpt": {"nobody@a.test": "550 5.1.1 No such user here", "nobody2@a.test": "550 5.1.1 No such user here"}}'
B=$(stored sink); maddy_start keep; echo "$(now) maddy started again"
sleep 13
qlog "$ID"; echo "new bounces: $(($(stored sink) - B))"
AFTER=$(last_bounce); status_part "$AFTER"

section "C3.E3 fields about the message as a whole that only one of the two kinds of bounce has"
for f in "$FIRST" "$AFTER"; do status_part "$f" | sed '/^$/q' | cut -d: -f1 | sort > "$f.fields"; done
echo "only in the bounce of C3.E1: $(comm -23 "$FIRST.fields" "$AFTER.fields" | tr '\n' ' ')"
echo "only in the bounce of C3.E2: $(comm -13 "$FIRST.fields" "$AFTER.fields" | tr '\n' ' ')"
grep -n "Conn = nil\|Conn != nil" /app/internal/target/queue/queue.go

section "C3.E4 the same two-recipient message 40 times: the order of the recipients in the 40 bounces"
START=$(($(stored sink) + 1))
for i in $(seq 1 40); do send $ALICE nobody@a.test,nobody2@a.test "e4 $i" > /dev/null; done
sleep 4
END=$(stored sink)
for n in $(seq "$START" "$END"); do
	grep -i "^Final-Recipient" "$LAB/sink/msg-$n.eml" | tr -d '\r' | cut -d' ' -f3 | tr '\n' ' '; echo
done | sort | uniq -c
grep -n "range meta.RcptErrs" /app/internal/target/queue/queue.go

section "C3 done"
now
