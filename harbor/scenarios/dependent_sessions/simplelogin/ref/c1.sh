# C1: what the partner's endpoint receives, and what happens to an event when the endpoint has trouble.
. /tmp/src/ref/clib.sh
pkill -f "hook.py 8099" 2> /dev/null; pkill -f event_listener.py 2> /dev/null
rm -rf $L; mkdir -p $L
empty
$O setup 2>&1 | grep "^user" | sed -E 's/user [0-9]+ /user /'
hook
listener

section "C1.E1 a healthy endpoint: the linked user creates an alias and switches it off"
echo 200 > $L/mode
r=$(reqs); op create c-one@sl.local; op disable c-one@sl.local; sleep 2
echo "   requests at the endpoint within 2 s: $(( $(reqs) - r ))"; received 1 | sed 's/^/   got: /'; rows

section "C1.E2 the endpoint answers 500"
echo 500 > $L/mode
r=$(reqs); op enable c-one@sl.local; sleep 2
echo "   requests within 2 s: $(( $(reqs) - r ))"; rows
echo 200 > $L/mode; sleep 8
echo "   the endpoint is well again; 8 s later, new requests: $(( $(reqs) - r - 1 ))"; rows

section "C1.E3 the dead-letter process and that event, once the row is more than ten minutes old (made older here), endpoint answering 500"
echo 500 > $L/mode
$O age 11 > /dev/null 2>&1
r=$(reqs); t=$(date +%s.%N); dead_letter
for _ in $(seq 1 40); do [ "$($O rows 2>&1 | grep -c 'retry_count 10')" = 1 ] && break; sleep 0.5; done
first=$(grep "request $((r + 1)) (" $L/hook.log | awk '{print $1}'); last=$(grep "request $(reqs) (" $L/hook.log | awk '{print $1}')
echo "   requests by the dead-letter process: $(( $(reqs) - r )), all within $(python3 -c "print('one second' if $last - $first < 1 else 'about %d seconds' % round($last - $first))")"; rows
echo 200 > $L/mode; r=$(reqs); sleep 6
echo "   the endpoint is well again and the dead-letter process keeps running; 6 s later, new requests: $(( $(reqs) - r ))"; rows
kill $DEAD; ledger "endpoint answers 500"; empty

section "C1.E4 the endpoint answers 204 (a success without content)"
echo 204 > $L/mode
r=$(reqs); op disable c-one@sl.local; sleep 2
echo "   requests within 2 s: $(( $(reqs) - r ))"; rows
$O age 11 > /dev/null 2>&1; dead_letter
for _ in $(seq 1 40); do [ "$($O rows 2>&1 | grep -c 'retry_count 10')" = 1 ] && break; sleep 0.5; done
echo "   with the dead-letter process: requests for this one event in all: $(( $(reqs) - r ))"; rows
kill $DEAD; ledger "endpoint answers 204"; empty

section "C1.E5 the endpoint is not reachable (connection refused)"
kill $HOOK; sleep 0.5
op enable c-one@sl.local; sleep 2
rows
echo "   listener log: $(grep -c 'Exception processing event' $L/listener.log) line(s) 'Exception processing event'"
$O age 11 > /dev/null 2>&1; dead_letter; sleep 5
n=$(grep -c 'Exception processing event' $L/dead.log)
echo "   the dead-letter process in 5 s: $([ $n -gt 200 ] && echo 'more than 200' || echo $n) failed attempts logged"; rows
kill $DEAD; ledger "endpoint not reachable"; empty
hook

section "C1.E6 the endpoint takes the request and does not answer"
echo hang > $L/mode
r=$(reqs); op disable c-one@sl.local; sleep 2
echo "   requests: $(( $(reqs) - r )) (taken, not answered)"
echo 200 > $L/mode
op enable c-one@sl.local
sleep 20
echo "   20 s later, with the endpoint answering 200 to anything new: requests since: $(( $(reqs) - r - 1 ))"; rows
echo "   the listener's last log line: $(tail -1 $L/listener.log | logline | sed -E 's/event [0-9]+/event <id>/' | cut -c1-90)"
ledger "endpoint does not answer"
kill $LISTENER $HOOK 2> /dev/null
