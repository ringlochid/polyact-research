# Shared by the reference scripts: the application's environment and a few helpers. Each script prints labelled
# sections (=== <question>.E<n> ...) that the rubric items cite.
. /tmp/src/lab/env.sh
unset GNUPGHOME
LAB=/tmp/src/lab
section() { echo; echo "=== $1"; }
wait_for() { for _ in $(seq 1 80); do grep -q "$1" "$2" 2> /dev/null && return 0; sleep 0.5; done; echo "TIMED OUT waiting for '$1' in $2"; return 1; }
sink() { python $LAB/sink.py $1 $2 > $2/sink.out 2>&1 & SINK=$!; sleep 0.5; }              # sink <port> <dir>
handler() { # handler <port> <log> [VAR=value ...]: the mail handler, in the background; HANDLER is its process
	local port=$1 log=$2; shift 2
	local before=$(grep -c "Start mail controller" $log 2> /dev/null)
	env "$@" python email_handler.py -p $port >> $log 2>&1 &
	HANDLER=$!
	for _ in $(seq 1 80); do [ "$(grep -c 'Start mail controller' $log 2> /dev/null)" -gt "${before:-0}" ] && return 0; sleep 0.5; done
	echo "TIMED OUT waiting for the handler"; return 1
}
send() { python $LAB/send.py "$@"; }
# What the sender is told, with the time in words so that runs compare equal.
told() { sed -E 's/greeting after [0-9.]+ s, //; s/reply after 0\.[0-4][0-9]* s/reply at once/; s/reply after (0\.[5-9]|1\.[0-4])[0-9]* s/reply after about 1 s/; s/reply after (1\.[5-9]|2\.[0-4])[0-9]* s/reply after about 2 s/'; }
logline() { sed -E 's/^[^"]*"[^"]*" - //; s/ - [0-9a-f]{8}-[0-9a-f-]{27} - / - /'; }   # a log line without time, file and message id
count_mail() { ls $1/mail 2> /dev/null | wc -l; }
psql_test() { su postgres -c "psql -d test -At -F ' | ' -c \"$1\""; }
