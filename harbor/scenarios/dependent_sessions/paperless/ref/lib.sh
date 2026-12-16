#!/bin/bash
# Shared by the reference scripts of the paperless session. Run inside the task container as root.
#
# The lab is /tmp/lab. One stand-in Redis (lab/miniredis.py, 127.0.0.1:6379) serves every paperless instance; each
# instance has its own Redis database number, so their task queues are apart. An instance is a directory
# /tmp/lab/<name> with data, media, consume and scratch below it, configured only through PAPERLESS_ variables;
# the repository in /app is not changed. Each script writes its output to /tmp/lab/evidence/<task>.txt.
#
#     office    database 1      the office's system with its scan folder (C chain)
#     exports   database 2      the same configuration, for the other programs' files (A chain)
#     script    database 3      the same configuration with the pre-consume script (B chain)
#     old, new0 to new3         databases 4 to 8: the servers of the unrelated question (I1)
set -u
SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
LAB=/tmp/lab
EVIDENCE=$LAB/evidence
mkdir -p "$EVIDENCE"
export PYTHONWARNINGS=ignore

now() { date -u +%H:%M:%S; }
section() { printf '\n===== %s =====\n' "$*"; }
alive() { [ -n "${1:-}" ] && kill -0 "$1" 2> /dev/null && ! grep -q '^State:[[:space:]]*Z' "/proc/$1/status" 2> /dev/null; }

# system_once: what the container lacks. The worker cannot import its tasks without the zbar library, which comes
# from the distribution's packages. There is no Redis server either, and the distribution's redis-server package
# could not be fetched when this was written (404 at the security mirror), so lab/miniredis.py stands in for it:
# enough of the protocol for paperless's task queue.
system_once() {
	if ! python3 -c "from pyzbar import pyzbar" 2> /dev/null; then
		(apt-get update -qq && apt-get install -y -qq libzbar0) > $LAB/apt.out 2>&1
	fi
	python3 -c "from pyzbar import pyzbar" 2> /dev/null || { echo "the zbar library could not be installed: see $LAB/apt.out"; exit 1; }
}
redis_on() {
	system_once
	if ! alive "$(cat $LAB/redis.pid 2> /dev/null)"; then
		nohup python3 "$SRC/lab/miniredis.py" 6379 > $LAB/redis.out 2>&1 &
		echo $! > $LAB/redis.pid
		disown
		sleep 0.5
	fi
}

# use <instance> <redis database>: every later command of this shell works on that instance.
use() {
	I=$LAB/$1
	export PAPERLESS_DATA_DIR=$I/data PAPERLESS_MEDIA_ROOT=$I/media PAPERLESS_CONSUMPTION_DIR=$I/consume
	export PAPERLESS_SCRATCH_DIR=$I/scratch PAPERLESS_REDIS=redis://127.0.0.1:6379/$2
	export PAPERLESS_SECRET_KEY=lab PAPERLESS_TIME_ZONE=UTC PAPERLESS_TASK_WORKERS=1
	LOG=$I/data/log/paperless.log
}
pm() { (cd /app/src && python3 manage.py "$@"); }
# q <commands of lab/pq.py>: reads the instance's database and queue.
q() { (cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/pq.py" "$@"); }

# fresh: an empty instance. The migrated empty database is made once and copied.
fresh() {
	stop_all
	rm -rf "$I"
	mkdir -p "$I/data" "$I/media" "$I/consume" "$I/scratch"
	if [ ! -f $LAB/template.sqlite3 ]; then
		pm migrate > $LAB/migrate.out 2>&1
		cp "$I/data/db.sqlite3" $LAB/template.sqlite3
	else
		cp $LAB/template.sqlite3 "$I/data/db.sqlite3"
	fi
	(cd /app/src && python3 -c "import redis,os; redis.from_url(os.environ['PAPERLESS_REDIS']).flushdb()")
}

# The two long-running processes of an instance. Each gets its own process group so that it can be killed whole,
# as a machine that goes down kills it.
worker_start() {
	(cd /app/src || exit; setsid nohup python3 manage.py qcluster >> "$I/qcluster.out" 2>&1 < /dev/null & echo $! > "$I/qcluster.pid")
	sleep "${1:-3}"
}
consumer_start() {
	(cd /app/src || exit; setsid nohup python3 manage.py document_consumer >> "$I/consumer.out" 2>&1 < /dev/null & echo $! > "$I/consumer.pid")
	sleep "${1:-3}"
}
group_signal() { local pid; pid=$(cat "$I/$2.pid" 2> /dev/null); [ -n "$pid" ] && kill "-$1" -- "-$pid" 2> /dev/null; }
main_signal() { local pid; pid=$(cat "$I/$2.pid" 2> /dev/null); [ -n "$pid" ] && kill "-$1" "$pid" 2> /dev/null; }
# gone <process> <seconds>: waits until the process has exited; prints how long it took.
gone() {
	local pid start=$SECONDS; pid=$(cat "$I/$1.pid" 2> /dev/null)
	while alive "$pid" && [ $((SECONDS - start)) -lt "$2" ]; do sleep 0.5; done
	alive "$pid" && echo "$1 still running after $2 s" || echo "$1 exited after about $((SECONDS - start)) s"
}
stop_all() {
	[ -n "${I:-}" ] || return 0
	group_signal KILL consumer; group_signal KILL qcluster
	sleep 0.5
}

# settled <seconds>: waits until the queue is empty and nothing has been written to the log for 2 seconds.
settled() {
	local limit=${1:-40} start=$SECONDS size last=-1 same=0
	while [ $((SECONDS - start)) -lt "$limit" ]; do
		size=$(stat -c %s "$LOG" 2> /dev/null || echo 0)
		if [ "$size" = "$last" ]; then same=$((same + 1)); else same=0; fi
		last=$size
		[ $same -ge 2 ] && return 0
		sleep 1
	done
}
# log_since <line number>: the log from that line on, without the debug lines of the thumbnail and parser.
log_lines() { wc -l < "$LOG" 2> /dev/null || echo 0; }
log_since() { tail -n "+$(($1 + 1))" "$LOG" 2> /dev/null | grep -v -E 'Execute: |Deleting directory|Detected mime|Parser: |Generating thumbnail|Saving record' | cut -c1-260; }
out_since() { tail -n "+$(($2 + 1))" "$I/$1.out" 2> /dev/null | grep -v -E '^\s*$|Process-|ready for work|pushing tasks|monitoring at|guarding cluster|Q Cluster|running\.' | cut -c1-260; }
out_lines() { wc -l < "$I/$1.out" 2> /dev/null || echo 0; }

# doc <name> <text...>: writes a small text document into the instance's work area (not into the scan folder).
mkdoc() { mkdir -p "$I/work"; printf '%s\n' "${@:2}" > "$I/work/$1"; echo "$I/work/$1"; }

# office: the configuration of the office's system as the questions give it.
office() {
	export PAPERLESS_CONSUMER_POLLING=5 PAPERLESS_CONSUMER_POLLING_DELAY=2 PAPERLESS_CONSUMER_POLLING_RETRY_COUNT=5
	[ "${1:-}" = corrected ] && export PAPERLESS_CONSUMER_RECURSIVE=true PAPERLESS_CONSUMER_SUBDIRS_AS_TAGS=true
	C=$I/consume
	mkdir -p "$I/work"
}
show() { q docs "$@" -- tasks | cut -c1-230; }
folder() { echo "in the folder: $(cd "$C" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | tr '\n' ' ')"; }
# seen <text> <seconds>: waits until the text appears in paperless's log.
seen() { local i; for i in $(seq 1 $(($2 * 2))); do grep -q -- "$1" "$LOG" 2> /dev/null && return 0; sleep 0.5; done; echo "(did not see '$1' within $2 s)"; }
# taken <file> <seconds>: waits until the file is gone from the folder.
taken() { local i; for i in $(seq 1 $(($2 * 2))); do [ -e "$C/$1" ] || return 0; sleep 0.5; done; return 1; }
# quiet <seconds>: waits until the queue is empty and the log has been still for 2 s.
quiet() { sleep 1; settled "${1:-40}"; }
