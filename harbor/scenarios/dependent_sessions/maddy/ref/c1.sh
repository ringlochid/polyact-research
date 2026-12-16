#!/bin/bash
# Reference for C1: does the relay keep the promise "delivered, or kept and retried while the problem is temporary,
# or bounced with who failed and why". Starts the lab. About a minute and a half, 30 seconds of it one wait.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/c1.txt") 2>&1
servers
MAIN='{"rcpt": {"nobody@a.test": "550 5.1.1 No such user here", "busy@a.test": "451 4.3.0 Mailbox busy, try again later"}}'
rule main "$MAIN"
rule partner '{"rcpt": {"nobody@partner.test": "550 5.1.1 No such user here", "busy@partner.test": "451 4.3.0 Mailbox busy, try again later"}}'
rule sink '{}'
conf
maddy_start

section "C1.E0 the configuration (with the corrected bounce block)"
cat $LAB/maddy.conf

section "C1.E1 main route: one recipient taken, one refused for good (550 5.1.1)"
send $ALICE ok@a.test,nobody@a.test "e1"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "stored by the next server: $(stored main); bounces at the bounce server: $(stored sink); left in the queue: $(queued outq)"
echo "-- the bounce's delivery-status part:"; status_part "$(last_bounce)"
echo "-- its envelope: $(cat "$(last_bounce | sed 's/eml$/json/')")"

section "C1.E2 main route: the recipient is put off at RCPT TO (451 4.3.0)"
B=$(stored sink); send $ALICE busy@a.test "e2"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); left in the queue: $(queued outq)"; record outq "$ID" | head -1

section "C1.E3 main route: nothing listens on the next server's port"
server_stop main
B=$(stored sink); send $ALICE ok@a.test "e3"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); this message in the queue: $(ls $LAB/state/outq | grep -c "$ID")"
echo "-- the bounce's delivery-status part:"; status_part "$(last_bounce)" | grep -i "^Final-Recipient\|^Action\|^Status\|^Diagnostic"

section "C1.E4 main route: the next server answers MAIL FROM with 451"
rule main '{"mail_reply": "451 4.3.2 System not accepting network messages"}'; server_start main
B=$(stored sink); send $ALICE ok@a.test "e4"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); this message in the queue: $(ls $LAB/state/outq | grep -c "$ID")"

section "C1.E5 main route: the next server greets with 421"
server_stop main; rule main '{"greeting": "421 4.3.2 Service not available, closing transmission channel"}'; server_start main
B=$(stored sink); send $ALICE ok@a.test "e5"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); this message in the queue: $(ls $LAB/state/outq | grep -c "$ID")"

section "C1.E6 main route: the next server takes the connection and then says nothing (its process is stopped with SIGSTOP)"
server_stop main; rule main "$MAIN"; server_start main
kill -STOP "$(cat $LAB/main.pid)"
B=$(stored sink); S=$(stored main); send $ALICE ok@a.test "e6"; ID=$(id_of)
sleep 30
echo "30 s later: stored by the next server: $(($(stored main) - S)); new bounces: $(($(stored sink) - B)); queue log lines for the message: $(qlog "$ID" | wc -l); this message in the queue: $(ls $LAB/state/outq | grep -c "$ID.meta")"
grep "$ID" $LAB/maddy.log | grep "queue" | cut -c1-120
echo "-- timeouts or deadlines in the code that talks to the next server:"
grep -n "Timeout\|Deadline" /app/internal/smtpconn/smtpconn.go /app/internal/target/smtp_downstream/smtp_downstream.go || echo "(none)"
kill -CONT "$(cat $LAB/main.pid)"; sleep 2
echo "-- after the next server runs again:"; qlog "$ID"

section "C1.E7 partner route (max_tries 0): one recipient taken, one put off (451 4.3.0)"
B=$(stored sink); send $ALICE ok@partner.test,busy@partner.test "e7"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); left in the partner queue: $(queued partnerq); log lines about the message that say 'not delivered' or 'DSN': $(grep "$ID" $LAB/maddy.log | grep -c 'not delivered\|DSN')"

section "C1.E8 partner route: one recipient refused for good, one put off"
B=$(stored sink); send $ALICE nobody@partner.test,busy@partner.test "e8"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B))"
echo "-- the bounce's delivery-status part:"; status_part "$(last_bounce)" | grep -i "^Final-Recipient\|^Action\|^Status\|^Diagnostic"

section "C1.E9 a sender outside customers.test, one recipient refused for good (main route)"
B=$(stored sink); send $BOB nobody@a.test "e9"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); this message in the queue: $(ls $LAB/state/outq | grep -c "$ID")"

section "C1.E11 mail-in refuses the bounce (it does not know the sender's mailbox)"
rule sink '{"rcpt": {"alice@customers.test": "550 5.1.1 No such user here"}}'
B=$(stored sink); send $ALICE nobody@a.test "e11"; sleep 1.5; ID=$(id_of)
qlog "$ID"
echo "new bounces: $(($(stored sink) - B)); this message in the queue: $(ls $LAB/state/outq | grep -c "$ID")"
rule sink '{}'
echo "-- the same when nothing listens on mail-in's port:"
server_stop sink
B=$(stored sink); send $ALICE nobody@a.test "e11b"; sleep 1.5; ID=$(id_of)
qlog "$ID" | tail -2
echo "this message in the queue: $(ls $LAB/state/outq | grep -c "$ID")"
server_start sink
echo "bounces that arrived after mail-in was back: $(($(stored sink) - B))"

section "C1.E10 where the code decides (internal/target/queue/queue.go)"
grep -n "perr.Failed = append(perr.Failed, meta.To...)\|len(meta.FailedRcpts)+len(meta.TemporaryFailedRcpts) != 0\|meta.TriesCount == q.maxTries ||\|TemporaryFailedRcpts = " /app/internal/target/queue/queue.go
grep -n "ctxInfo\[\"smtp_enchcode\"\]" /app/internal/target/queue/queue.go

section "C1 done"
now
