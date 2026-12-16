#!/bin/bash
# B2: the outputs of B1 on runs that end early or badly, with the target and scripts of the first three questions in
# /tmp/k6a (API port 6584).
. "$(dirname "$0")/lib.sh"
W=/tmp/k6a; target $W 8301; cd $W
cat > ending.js <<'JS'
// 2 VUs for 10 seconds, a request every 100 ms each, to the path P; thresholds T; A makes the script abort itself.
import http from 'k6/http';
import { sleep } from 'k6';
import exec from 'k6/execution';
export const options = { vus: 2, duration: '10s', thresholds: JSON.parse(__ENV.T || '{}') };
export default function () { http.get('http://127.0.0.1:8301' + (__ENV.P || '/ok')); if (__ENV.A && exec.instance.iterationsCompleted > 10) { exec.test.abort('enough'); } sleep(0.1); }
export function teardown() { console.log('teardown ran'); }
export function handleSummary(data) { return { 'hs.json': JSON.stringify({ requests: data.metrics.http_reqs.values.count }), stdout: 'handleSummary ran\n' }; }
JS
# Starts ending.js with every output.
start() { rm -f o.json o.json.gz o.csv se.json hs.json code; ( $K run --quiet --no-color --address 127.0.0.1:6584 --out json=o.json --out json=o.json.gz --out csv=o.csv --summary-export=se.json "$@" ending.js > out.txt 2> err.txt; echo $? > code ) & }
pid() { pgrep -f "k6 run --quiet --no-color --address 127.0.0.1:6584" | head -1; }
done_() { for i in $(seq 1 100); do [ -e code ] && return 0; sleep 0.2; done; }
# Waits until o.json has just been written to (its size changed), so that what follows happens between two writes.
justwritten() { local a b; a=$(stat -c %s o.json 2>/dev/null || echo 0); for i in $(seq 1 100); do b=$(stat -c %s o.json 2>/dev/null || echo 0); [ "$b" != "$a" ] && [ "$b" != 0 ] && [ "$a" != 0 ] && return 0; a=$b; sleep 0.05; done; }
report() {
	echo "    exit status: $(cat code 2>/dev/null || echo '(none recorded: the process was killed)')"
	echo "    o.json: $(python3 -c "
import json
n = bad = 0
for l in open('o.json'):
    n += 1
    try: json.loads(l)
    except Exception: bad += 1
print('every line is JSON' if n and not bad else '%d of %d lines are not JSON' % (bad, n))")"
	echo "    o.json.gz: $(if gzip -t o.json.gz 2>/dev/null; then echo "a whole gzip file, with as many lines as o.json: $([ "$(zcat o.json.gz | wc -l)" = "$(wc -l < o.json)" ] && echo yes || echo no)"; else echo "cannot be read as a gzip file (gzip -t fails)"; fi)"
	echo "    o.csv: as many http_reqs rows as o.json has http_reqs points: $([ "$(grep -c '^http_reqs,' o.csv 2>/dev/null)" = "$(points o.json http_reqs)" ] && echo yes || echo no)"
	echo "    --summary-export file: $(ls se.json 2>/dev/null || echo 'not written') ; handleSummary's file: $(if [ -e hs.json ]; then echo "written, and its request count is the number of http_reqs points in o.json: $([ "$(python3 -c 'import json; print(json.load(open("hs.json"))["requests"])')" = "$(points o.json http_reqs)" ] && echo yes || echo no)"; else echo 'not written'; fi) ; printed: [$(tr '\n' ' ' < out.txt)] ; teardown ran: $(grep -q 'teardown ran' err.txt && echo yes || echo no)"
	local e; e=$(logs 1 'level=error' 170); [ -n "$e" ] && echo "    log: $e"
}

echo "== E1. a run that ends well, for comparison (3 s)"
start --duration 3s; done_; report
echo "== E2. a threshold crossed, found at the end (3 s; every request a 503)"
start -e P=/status/503 --duration 3s -e T='{"http_req_failed":["rate<0.1"]}'; done_; report
echo "== E3. abortOnFail (every request a 503)"
start -e P=/status/503 -e T='{"http_req_failed":[{"threshold":"rate<0.1","abortOnFail":true}]}'; done_; report
echo "== E4. exec.test.abort() from the script"
start -e A=1; done_; report
echo "== E5. stopped from outside: SIGINT after 2 s"
start; sleep 2; kill -INT $(pid); done_; report
echo "== E6. stopped from outside: SIGTERM after 2 s"
start; sleep 2; kill -TERM $(pid); done_; report
echo "== E7. stopped from outside: the REST API after 2 s"
start; sleep 2; curl -s -m 3 -X PATCH -d '{"data":{"type":"status","id":"default","attributes":{"stopped":true}}}' http://127.0.0.1:6584/v1/status > /dev/null; done_; report
echo "== E8. stopped from outside: SIGKILL, half a second after o.json was last written to"
B=$(curl -s http://127.0.0.1:8301/count | python3 -c "import json, sys; print(json.load(sys.stdin).get('/kill', 0))")
start -e P=/kill 2> /dev/null; sleep 1.5; justwritten; sleep 0.5; kill -KILL $(pid) 2> /dev/null; sleep 1; report
N=$(( $(curl -s http://127.0.0.1:8301/count | python3 -c "import json, sys; print(json.load(sys.stdin).get('/kill', 0))") - B ))
echo "    requests the target answered in this run, against http_reqs points in o.json: o.json has fewer: $([ "$(points o.json http_reqs)" -lt "$N" ] && echo yes || echo no)"
echo "== E9. what is left"
echo "  in /tmp/k6a: $(ls $W | grep -v -E 'out.txt|err.txt|code' | tr '\n' ' ')"
