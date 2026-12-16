# Helpers of the reference scripts of the k6 session.
#   kbuild                     builds k6 once, to /tmp/k6-bin/k6 (the repository is not changed)
#   target <dir> <port>        starts the local HTTP target (target.js, copied into <dir>) if it is not running
#   k <api port> <args...>     runs "k6 run" with its REST API on that port; standard output goes to out.txt, the
#                              log to err.txt (in the current directory); prints "exit <status>"
#   logs [n] [pattern]         the log lines of the last run without their times, the first n
#   summary <pattern>          the lines of the last run's summary that match, without rates per second and
#                              without the values of timings (they differ from run to run)
K=/tmp/k6-bin/k6
export K6_NO_USAGE_REPORT=true
kbuild() { [ -x $K ] || ( mkdir -p /tmp/k6-bin && cd /app && GOFLAGS=-mod=mod GOPROXY=off go build -o $K . 2> /tmp/k6-bin/build.log ); }
target() {
	mkdir -p $1; cp "$(dirname "${BASH_SOURCE[0]}")/target.js" $1/target.js
	nc -z 127.0.0.1 $2 2>/dev/null && return 0
	( cd $1; setsid nohup node $1/target.js $2 > $1/target.log 2>&1 < /dev/null & )
	for i in $(seq 1 40); do nc -z 127.0.0.1 $2 2>/dev/null && return 0; sleep 0.25; done
}
k() { local port=$1; shift; $K run --quiet --no-color --address 127.0.0.1:$port "$@" > out.txt 2> err.txt; echo "exit $?"; }
logs() { sed -E 's/time="[^"]*" //' err.txt | grep -E "${2:-.}" | cut -c1-${3:-230} | head -${1:-3}; }
summary() { grep -E "$1" out.txt | sed -E 's/[[:space:]]+/ /g; s/^ //; s# [0-9.]+/s##; s/: avg=.*/: (a line of timings)/' | cut -c1-160; }
# How many of a metric's samples the last run's JSON output has: points <file> <metric>
points() { grep -c "\"metric\":\"$2\",\"type\":\"Point\"" "$1" 2>/dev/null || echo 0; }
alive() { [ -r /proc/$1/status ] && ! grep -q '^State:[[:space:]]*Z' /proc/$1/status; }
