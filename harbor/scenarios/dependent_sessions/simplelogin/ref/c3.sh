# C3: the reconciliation. Uses what the tests of C1 and C2 left: the endpoint's record and the ledger of rows.
. /tmp/src/ref/clib.sh
pkill -f "hook.py 8099" 2> /dev/null; pkill -f event_listener.py 2> /dev/null; sleep 0.5

section "C3.E1 the rows each earlier test left in sync_event"
cat $L/ledger.txt

section "C3.E2 the requests of the earlier tests that the endpoint did not answer with 200: how many times each event was sent"
received 1 | grep -v "answered: 200" | sort | uniq -c | sed -E 's/^ +([0-9]+) /\1 x  /; s/^/   /'
echo "   different request bodies among the requests answered 204: $(python3 $LAB/hook_bodies.py $L 204)"
echo "   (the requests answered 200 are left out: each of those was a change of its own)"

section "C3.E3 are the rows that are left ever sent again? endpoint well, both processes running, rows of each kind more than ten minutes old"
empty
hook; echo 500 > $L/mode
listener
op enable c-one@sl.local; sleep 2
$O age 11 > /dev/null 2>&1; dead_letter
for _ in $(seq 1 40); do [ "$($O rows 2>&1 | grep -c 'retry_count 10')" = 1 ] && break; sleep 0.5; done
kill $DEAD $LISTENER; sleep 0.5
echo 200 > $L/mode
op disable c-one@sl.local
echo "   the table now: a row given up on at the tenth try, and a row made while no listener ran:"; rows
$O age 11 > /dev/null 2>&1
listener; dead_letter
r=$(reqs); sleep 8
echo "   8 s with both processes running: requests: $(( $(reqs) - r ))"; received $((r + 1)) | sed 's/^/   got: /'; rows
kill $DEAD $LISTENER; empty

section "C3.E4 the order in which the endpoint gets two changes of one alias when the first of them failed"
listener
echo 500 > $L/mode
r=$(reqs)
op enable c-one@sl.local; sleep 2
echo 200 > $L/mode
op disable c-one@sl.local; sleep 2
$O age 11 > /dev/null 2>&1; dead_letter; sleep 6
received $((r + 1)) | sed 's/^/   endpoint got, in this order: /'
$O state c-one@sl.local 2>&1 | grep "^state" | sed 's/^/   /'
rows
kill $DEAD $LISTENER $HOOK 2> /dev/null
