#!/bin/bash
# C3: two tests started with the same API address: with the default address (localhost:6565, which nobody gave on
# the command line), and with the same address given to both with --address. Goes on with watch.js in /tmp/k6c.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6c; cd $W
PATCH='{"data":{"type":"status","id":"default","attributes":{"stopped":true}}}'
st() { curl -s -m 3 http://$1/v1/status | python3 -c 'import json, sys; a = json.load(sys.stdin)["data"]["attributes"]; print(", ".join("%s %s" % (k, str(a[k]).lower()) for k in ("running", "vus", "vus-max", "stopped")))' 2>/dev/null || echo "no answer (connection refused)"; }
kc() { $K "$@" 2>&1 | sed -E 's/time="[^"]*" //' | tr '\n' ' ' | sed -E 's/[[:space:]]+/ /g' | cut -c1-230; echo " [exit ${PIPESTATUS[0]}]"; }
# run <directory> <options as JSON> [k6 arguments]: a test in the background; its exit status goes to <directory>/code
run() { local d=$1 o=$2; shift 2; mkdir -p $d; rm -f $d/code; ( cd $d; $K run --quiet --no-color "$@" -e O="$o" ../watch.js > out.txt 2> err.txt; echo $? > code ) & }
state() { if [ -e $1/code ]; then echo "ended, exit status $(cat $1/code)"; else echo "still running"; fi; }
log1() { sed -E 's/time="[^"]*" //' $1/err.txt | grep -v 'teardown ran' | cut -c1-200 | head -1; }
wait_() { for i in $(seq 1 ${2:-60}); do [ -e $1/code ] && return 0; sleep 0.2; done; }

echo "== E1. the default address: a first test (2 VUs, 30 s), no --address given"
run first '{"vus": 2, "duration": "30s"}'; sleep 2
echo "  status at localhost:6565: $(st localhost:6565)"

echo "== E2. a second test is started the same way (5 VUs, 8 s)"
run second '{"vus": 5, "duration": "8s"}'; sleep 2
echo "  the second's log: $(log1 second)"
echo "  the second test: $(state second)"
echo "  status at localhost:6565: $(st localhost:6565)"
echo "  k6 status: $(kc status)"

echo "== E3. a stop sent to the address while both run"
echo "  PATCH /v1/status with stopped true: $(curl -s -m 3 -X PATCH -d "$PATCH" http://localhost:6565/v1/status | cut -c1-150)"
wait_ first 30
echo "  the first test: $(state first) ; log: $(log1 first)"
echo "  the second test: $(state second)"

echo "== E4. the first has ended, the second still runs"
echo "  status at localhost:6565: $(st localhost:6565)"
echo "  k6 status: $(kc status)"
wait_ second 60
echo "  the second test in the end: $(state second) ; its summary has its beats: $(grep -c 'beats' second/out.txt) line ; teardown ran: $(grep -q 'teardown ran' second/err.txt && echo yes || echo no)"

echo "== E5. the same address given to both with --address 127.0.0.1:6603"
run first '{"vus": 2, "duration": "30s"}' --address 127.0.0.1:6603; sleep 2
run second '{"vus": 5, "duration": "8s"}' --address 127.0.0.1:6603; sleep 2
echo "  the second's log: $(log1 second)"
echo "  the second test: $(state second) ; beats in its summary: $(grep -c 'beats' second/out.txt) line ; teardown ran: $(grep -q 'teardown ran' second/err.txt && echo yes || echo no)"
echo "  status at 127.0.0.1:6603: $(st 127.0.0.1:6603)"
curl -s -m 3 -X PATCH -d "$PATCH" http://127.0.0.1:6603/v1/status > /dev/null; wait_ first 30
echo "  (the first stopped through the API: $(state first))"

echo "== E6. each with an address of its own (6604 and 6605)"
run first '{"vus": 2, "duration": "20s"}' --address 127.0.0.1:6604
run second '{"vus": 5, "duration": "20s"}' --address 127.0.0.1:6605
sleep 2
echo "  at 6604: $(st 127.0.0.1:6604) ; at 6605: $(st 127.0.0.1:6605)"
curl -s -m 3 -X PATCH -d "$PATCH" http://127.0.0.1:6605/v1/status > /dev/null; wait_ second 30
echo "  a stop sent to 6605: the second: $(state second) ; the first: $(state first)"
curl -s -m 3 -X PATCH -d "$PATCH" http://127.0.0.1:6604/v1/status > /dev/null; wait_ first 30
