# Shared by the three reference scripts on partner events.
. /tmp/src/ref/lib.sh
unset EVENT_WEBHOOK_DISABLE
export EVENT_WEBHOOK=http://127.0.0.1:8099/hook
L=/tmp/lab/events
O="python $LAB/c_ops.py"
hook() { python $LAB/hook.py 8099 $L >> $L/hook.out 2>&1 & HOOK=$!; sleep 0.7; }
listener() { python event_listener.py listener > ${1:-$L/listener.log} 2>&1 & LISTENER=$!; wait_for "Starting to listen" ${1:-$L/listener.log}; }
dead_letter() { python event_listener.py dead_letter > $L/dead.log 2>&1 & DEAD=$!; }
reqs() { grep -c "request [0-9]* (" $L/hook.log 2> /dev/null || true; }
rows() { $O rows 2>&1 | grep "^sync_event" | sed -E 's/^sync_event [0-9]+:/row:/; s/^/   /'; }
op() { $O "$@" 2>&1 | grep -E "^(create|disable|enable|delete) " | sed -E 's/ at [0-9:]+$//; s/^/   the user does: /'; }
received() { $O received $L $1 2>&1 | grep "^request" | sed -E 's/^request [0-9]+: //' ; }
# The rows a test leaves are written to the ledger before the table is emptied for the next test.
ledger() { { echo "after the test '$1':"; $O rows 2>&1 | grep "^sync_event [0-9]" | sed -E 's/^sync_event [0-9]+:/   row:/'; } >> $L/ledger.txt; }
empty() { psql_test "truncate sync_event" > /dev/null 2>&1; }
