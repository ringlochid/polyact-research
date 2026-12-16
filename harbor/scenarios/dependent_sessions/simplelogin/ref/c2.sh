# C2: restarts and more than one listener. Uses C1's stand-in endpoint, linked user and alias, and its ledger.
. /tmp/src/ref/clib.sh
pkill -f "hook.py 8099" 2> /dev/null; pkill -f event_listener.py 2> /dev/null; sleep 0.5
empty
hook
echo 200 > $L/mode

section "C2.E1 two changes are made while no listener runs; then the listener is started"
op disable c-one@sl.local; op enable c-one@sl.local
r=$(reqs); listener; sleep 6
echo "   6 s after the listener's start: requests: $(( $(reqs) - r ))"; rows
op disable c-one@sl.local; sleep 2
echo "   after a change made now: requests: $(( $(reqs) - r ))"; received $((r + 1)) | sed 's/^/   got: /'; rows
ledger "changes made while no listener ran"; empty

section "C2.E2 Postgres is restarted under the running listener (service postgresql restart)"
service postgresql restart > /dev/null 2>&1; sleep 8
echo "   the listener process is alive: $(kill -0 $LISTENER 2> /dev/null && echo yes || echo no)"
grep -E "Error listening to events|Starting to listen" $L/listener.log | logline | sed 's/^/   listener log: /'

section "C2.E3 the first changes after that restart"
r=$(reqs); op enable c-one@sl.local; sleep 3
echo "   requests for the first change: $(( $(reqs) - r ))"
grep -E "Error getting event" $L/listener.log | logline | cut -c1-140 | sed 's/^/   listener log: /'
rows
r=$(reqs); op disable c-one@sl.local; sleep 3
echo "   requests for the second change: $(( $(reqs) - r ))"; rows
ledger "first change after a restart of Postgres"; empty

section "C2.E4 Postgres is away for 12 seconds (stop, wait, start)"
service postgresql stop > /dev/null 2>&1; sleep 12; service postgresql start > /dev/null 2>&1; sleep 4
echo "   the listener process is alive: $(kill -0 $LISTENER 2> /dev/null && echo yes || echo no)"
echo "   the end of its log: $(grep -E "^(psycopg2|sqlalchemy)[A-Za-z.]*Error|OperationalError" $L/listener.log | tail -1 | cut -c1-110)"
r=$(reqs); op enable c-one@sl.local; sleep 3
echo "   a change made now: requests: $(( $(reqs) - r ))"; rows
ledger "change made after the listener died"; empty

section "C2.E5 two listeners, both well, and one change"
listener $L/listener-a.log; LA=$LISTENER
listener $L/listener-b.log; LB=$LISTENER
r=$(reqs); op disable c-one@sl.local; sleep 3
echo "   requests: $(( $(reqs) - r )); 'sent successfully' in the first listener's log: $(grep -c 'sent successfully' $L/listener-a.log), in the second's: $(grep -c 'sent successfully' $L/listener-b.log) (one of the two)" | sed -E 's/log: 1, in the second.s: 0|log: 0, in the second.s: 1/log and the second listener'"'"'s log together: 1/'
rows
kill $LB

section "C2.E6 a second listener beside one that is stuck on an endpoint that does not answer"
echo hang > $L/mode
r=$(reqs); op enable c-one@sl.local; sleep 2
echo "   the first listener has sent the request and waits: requests: $(( $(reqs) - r ))"
echo 200 > $L/mode
listener $L/listener-b.log; LB=$LISTENER
r=$(reqs); op disable c-one@sl.local; sleep 3
echo "   a change made now: requests: $(( $(reqs) - r )), sent by the second listener: $(grep -c 'sent successfully' $L/listener-b.log)"; rows
ledger "a listener stuck, a second one beside it"
kill $LA $LB $HOOK 2> /dev/null
