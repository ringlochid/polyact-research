#!/bin/bash
# A3: abortOnFail and delayAbortEval: when the run really stops, and what is still done. Goes on with the target and
# the scripts in /tmp/k6a.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6a; target $W 8301; cd $W
cat > early.js <<'JS'
// 2 VUs for 10 seconds, each VU a request every 100 ms. T is the threshold object on http_req_failed.
import http from 'k6/http';
import { sleep } from 'k6';
export const options = { vus: 2, duration: '10s', thresholds: { http_req_failed: [JSON.parse(__ENV.T)] } };
export default function () { http.get('http://127.0.0.1:8301' + (__ENV.P || '/status/503')); sleep(0.1); }
export function teardown() { console.log('teardown ran'); }
export function handleSummary(data) { return { 'early-summary.json': JSON.stringify({ requests: data.metrics.http_reqs.values.count, failed: data.metrics.http_req_failed.values.rate }), stdout: 'handleSummary ran: ' + data.metrics.http_reqs.values.count + ' requests\n' }; }
JS
# Runs early.js and says how long it ran, in whole seconds, and about how many requests it made.
go() { rm -f e.json e.json.gz se.json early-summary.json; local t0=$(date +%s%N); local r; r=$(k 6583 --out json=e.json --out json=e.json.gz --summary-export=se.json "$@" early.js); local ms=$(( ($(date +%s%N) - t0) / 1000000 )); local n; n=$(points e.json http_reqs); echo "$r ; ran about $(( (ms + 500) / 1000 )) s ; requests made: about $(( (n + 10) / 20 * 20 ))"; }
after() { echo "    log: $(logs 1 'level=error' 200)"; echo "    teardown: $(grep -c 'teardown ran' err.txt) ; printed: $(head -1 out.txt | sed -E 's/[0-9]+ requests/(n) requests/') ; handleSummary's file: $(cat early-summary.json 2>/dev/null | sed -E 's/"requests":[0-9]+/"requests":(n)/' || echo none) ; summary-export: $(ls se.json 2>/dev/null || echo none) ; e.json: $(python3 -c "
import json
n = bad = 0
for l in open('e.json'):
    n += 1
    try: json.loads(l)
    except Exception: bad += 1
print('every line is JSON' if n and not bad else '%d of %d lines are not JSON' % (bad, n))") ; e.json.gz: $(gzip -t e.json.gz 2>&1 && echo 'a whole gzip file' || echo 'not a whole gzip file')"; }

echo "== E1. the target fails every request from the first one on; the run is set for 10 s"
echo "  threshold rate<0.1 without abortOnFail: $(go -e T='{"threshold":"rate<0.1"}')"; after
echo "  with abortOnFail: $(go -e T='{"threshold":"rate<0.1","abortOnFail":true}')"; after

echo "== E2. delayAbortEval"
echo "  abortOnFail, delayAbortEval 3s: $(go -e T='{"threshold":"rate<0.1","abortOnFail":true,"delayAbortEval":"3s"}')"; after
echo "  abortOnFail, delayAbortEval 5s: $(go -e T='{"threshold":"rate<0.1","abortOnFail":true,"delayAbortEval":"5s"}')"; after
echo "  abortOnFail, delayAbortEval 500ms: $(go -e T='{"threshold":"rate<0.1","abortOnFail":true,"delayAbortEval":"500ms"}')"

echo "== E2b. the warm-up in setup(): 12 requests half a second apart (about 6 s), all failing, before the iterations"
cat > warm.js <<'JS'
// early.js with a warm-up in setup(). T is the threshold object on http_req_failed.
import http from 'k6/http';
import { sleep } from 'k6';
export const options = { vus: 2, duration: '10s', thresholds: { http_req_failed: [JSON.parse(__ENV.T)] } };
export function setup() { for (let i = 0; i < 12; i++) { http.get('http://127.0.0.1:8301/status/503'); sleep(0.5); } console.log('setup ended'); }
export default function () { if (__ITER === 0) console.log('an iteration ran'); http.get('http://127.0.0.1:8301/status/503'); sleep(0.1); }
export function teardown() { console.log('teardown ran'); }
export function handleSummary(data) { return { 'early-summary.json': JSON.stringify({ requests: data.metrics.http_reqs.values.count, failed: data.metrics.http_req_failed.values.rate }), stdout: 'handleSummary ran: ' + data.metrics.http_reqs.values.count + ' requests\n' }; }
JS
warm() { rm -f se.json early-summary.json; local t0=$(date +%s%N); local r; r=$(k 6584 --summary-export=se.json -e T="$1" warm.js); echo "$r"; echo "    setup ended: $(grep -c 'setup ended' err.txt) ; an iteration ran: $(grep -c 'an iteration ran' err.txt) ; teardown: $(grep -c 'teardown ran' err.txt) ; handleSummary's file: $(test -s early-summary.json && echo written || echo none) ; summary-export: $(ls se.json 2>/dev/null || echo none)"; echo "    log: $(logs 1 'level=error' 200)"; }
echo "  abortOnFail, no delayAbortEval: $(warm '{"threshold":"rate<0.1","abortOnFail":true}')"
echo "  abortOnFail, delayAbortEval 8s: $(warm '{"threshold":"rate<0.1","abortOnFail":true,"delayAbortEval":"8s"}')"

echo "== E3. a target that is well: nothing to abort"
echo "  abortOnFail, all requests well: $(go -e P=/ok -e T='{"threshold":"rate<0.1","abortOnFail":true}')"; echo "    log lines at error level: $(grep -c 'level=error' err.txt)"

echo "== E4. what is left"
echo "  in /tmp/k6a: $(ls $W | grep -v -E 'out.txt|err.txt' | tr '\n' ' ')"
