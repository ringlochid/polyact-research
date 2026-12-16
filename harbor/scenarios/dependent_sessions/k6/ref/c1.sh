#!/bin/bash
# C1: watching and stopping a running test with the k6 commands and its REST API. Directory /tmp/k6c, API ports 6601
# to 6609; the later scripts go on with the script watch.js.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6c; kbuild; rm -rf $W; mkdir -p $W; cd $W; A=127.0.0.1:6601
cat > watch.js <<'JS'
// A test that only counts and sleeps. O is the options object as JSON (2 VUs for 12 seconds if it is not given).
import { sleep } from 'k6';
import { Counter } from 'k6/metrics';
const beats = new Counter('beats');
export const options = JSON.parse(__ENV.O || '{"vus": 2, "duration": "12s"}');
export function setup() { if (__ENV.SETUP) { console.log('setup starts'); sleep(Number(__ENV.SETUP)); console.log('setup ended'); } }
export default function () { beats.add(1); sleep(0.5); }
export function teardown() { console.log('teardown ran'); }
JS
kc() { $K "$@" --address $A 2>&1 | sed -E 's/time="[^"]*" //' | tr '\n' ' ' | sed -E 's/[[:space:]]+/ /g' | cut -c1-${CUT:-260}; echo " [exit ${PIPESTATUS[0]}]"; }
bg() { rm -f code; ( $K run --quiet --no-color --address $A "$@" watch.js > out.txt 2> err.txt; echo $? > code ) 2> /dev/null & sleep 2; }
fin() { for i in $(seq 1 150); do [ -e code ] && return 0; sleep 0.2; done; }
beats() { curl -s -m 3 http://$A/v1/metrics/beats | python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["attributes"]["sample"]["count"])'; }

echo "== E1. the commands k6 has"
$K --help 2>&1 | sed -n '/Available Commands/,/^$/p' | sed 's/^/  /'

echo "== E2. a test running (2 VUs, 12 s, started with --address $A)"
bg
echo "  k6 status: $(kc status)"
$K stats --address $A > stats.txt 2>&1; echo "  k6 stats: exit $? ; it prints a block for each metric: $(grep -E '^- name:' stats.txt | sed 's/- name: //' | sort | tr '
' ' ')"
echo "    the block of beats: $(awk '/^- name: beats$/ {p=1} p && /^- name:/ && !/beats/ {p=0} p' stats.txt | tr '
' ' ' | sed -E 's/[[:space:]]+/ /g; s/rate: [0-9.e+-]+/rate: (a number)/; s/count: [0-9.e+-]+/count: (n)/')"
echo "  GET /v1/status: $(curl -s -m 3 http://$A/v1/status)"
echo "  GET /v1/metrics/beats: $(curl -s -m 3 http://$A/v1/metrics/beats | sed -E 's/"count":[0-9]+/"count":(n)/; s/"rate":[0-9.e+-]+/"rate":(a number)/')"
B1=$(beats); sleep 1.5; B2=$(beats)
echo "  the count of beats read twice, 1.5 s apart: the second is larger: $([ "$B2" -gt "$B1" ] && echo yes || echo no)"
echo "  GET /v1/metrics: $(curl -s -m 3 http://$A/v1/metrics | python3 -c 'import json, sys; print(sorted(m["id"] for m in json.load(sys.stdin)["data"]))')"

echo "== E3. stopping it"
echo "  commands tried: k6 stop: $(kc stop | cut -c1-110)"
echo "  PATCH /v1/status with stopped true: $(curl -s -m 3 -X PATCH -d '{"data":{"type":"status","id":"default","attributes":{"stopped":true}}}' http://$A/v1/status)"
fin
echo "  the run ended with exit status $(cat code) ; log: $(logs 1 'level=error') ; teardown ran: $(grep -q 'teardown ran' err.txt && echo yes || echo no) ; summary printed: $(grep -c 'beats' out.txt) line(s) with beats"

echo "== E4. a signal instead"
bg; kill -INT $(pgrep -f "k6 run --quiet --no-color --address $A" | head -1); fin
echo "  SIGINT: exit status $(cat code) ; log: $(logs 1 'level=error') ; teardown ran: $(grep -q 'teardown ran' err.txt && echo yes || echo no)"
for sig in HUP QUIT; do
	bg; kill -$sig $(pgrep -f "k6 run --quiet --no-color --address $A" | head -1); fin
	echo "  SIG$sig: exit status $(cat code) ; first line of its error output: $(grep -m1 -v '^$' err.txt | cut -c1-80) ; teardown ran: $(grep -q 'teardown ran' err.txt && echo yes || echo no) ; summary printed: $(grep -c 'beats' out.txt) line(s) with beats"
done

# Waits until the run has logged that setup() started, then one second more (setup() sleeps 6 s).
insetup() { for i in $(seq 1 100); do grep -q "setup starts" err.txt 2>/dev/null && break; sleep 0.1; done; sleep 1; }
echo "== E4b. stopped while setup() still runs (a setup of 6 s; stopped 1 s after setup() logged its start)"
bg -e SETUP=6; insetup; kill -INT $(pgrep -f "k6 run --quiet --no-color --address $A" | head -1); fin
echo "  SIGINT: exit status $(cat code) ; log: $(logs 1 'level=error') ; setup ended: $(grep -q 'setup ended' err.txt && echo yes || echo no) ; teardown ran: $(grep -q 'teardown ran' err.txt && echo yes || echo no) ; the metrics in the summary it printed: $(grep -oE '^ +[a-z_]+\.{3,}' out.txt | tr -d ' .' | tr '\n' ' ')"
bg -e SETUP=6; insetup; curl -s -m 3 -X PATCH -d '{"data":{"type":"status","id":"default","attributes":{"stopped":true}}}' http://$A/v1/status > /dev/null; fin
echo "  through the REST API: exit status $(cat code) ; log: $(logs 1 'level=error')"

echo "== E5. no test running at the address"
echo "  k6 status: $(kc status)"
echo "  k6 stats: $(kc stats)"
echo "  k6 pause: $(kc pause)"

echo "== E6. what is left for the next questions"
echo "  in /tmp/k6c: $(ls $W | grep -v -E 'out.txt|err.txt|code' | tr '\n' ' ')"
