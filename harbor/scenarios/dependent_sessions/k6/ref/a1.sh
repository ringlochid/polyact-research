#!/bin/bash
# A1: what makes a k6 run exit with something other than 0. Directory /tmp/k6a, a local target on port 8301, API
# ports 6581 to 6589; the later scripts go on with the target and the scripts.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6a; kbuild; rm -rf $W; mkdir -p $W; target $W 8301; cd $W
cat > gate.js <<'JS'
// The pipeline's test: a few requests, a check on each. P is the path asked for (/ok, /status/503, /flaky/4,
// /slow/300), T the thresholds as JSON, M what else the script does (throw, throwsome, fail, abort).
import http from 'k6/http';
import { check, fail } from 'k6';
import exec from 'k6/execution';
export const options = { scenarios: { gate: { executor: 'per-vu-iterations', vus: 2, iterations: 10 } }, thresholds: JSON.parse(__ENV.T || '{}') };
const base = __ENV.BASE || 'http://127.0.0.1:8301';
export default function () {
  if (__ENV.M === 'throw') { throw new Error('boom'); }
  if (__ENV.M === 'throwsome' && __ITER % 2 === 1) { throw new Error('boom in an odd iteration'); }
  if (__ENV.M === 'fail') { fail('failed on purpose'); }
  if (__ENV.M === 'abort' && exec.instance.iterationsCompleted >= 4) { exec.test.abort('aborted on purpose'); }
  const r = http.get(base + (__ENV.P || '/ok'), { tags: { name: 'main' } });
  check(r, { 'status is 200': (x) => x.status === 200 });
}
JS
echo "== E1. the setup"
echo "  k6: $($K version | cut -c1-40) ; target: $(curl -s -m 3 http://127.0.0.1:8301/ok) on port 8301 ; script: /tmp/k6a/gate.js (2 VUs, 10 iterations each, one request and one check in each)"

echo "== E2. everything well"
echo "  $(k 6581 gate.js)"; summary 'status is 200|checks\.|http_req_failed|iterations\.' | sed 's/^/    /'

echo "== E3. responses that fail their checks"
echo "  every 4th answer is a 503: $(k 6581 -e P=/flaky/4 gate.js)"; summary 'status is 200|↳|checks\.|http_req_failed' | sed 's/^/    /'; echo "    log lines: $(wc -l < err.txt)"
echo "  every answer is a 503: $(k 6581 -e P=/status/503 gate.js)"; summary '↳|checks\.|http_req_failed' | sed 's/^/    /'

echo "== E4. requests that fail outright (nothing listens on the port asked)"
echo "  $(k 6581 -e BASE=http://127.0.0.1:8399 gate.js)"; summary '↳|checks\.|http_req_failed|http_reqs' | sed 's/^/    /'
echo "    log: $(logs 1) (and $(( $(wc -l < err.txt) - 1 )) more lines like it)"

echo "== E5. a threshold that is crossed"
echo "  http_req_failed rate<0.1 with every 4th answer a 503: $(k 6581 -e P=/flaky/4 -e T='{"http_req_failed":["rate<0.1"]}' gate.js)"; summary 'http_req_failed' | sed 's/^/    /'; echo "    log: $(logs 1)"
echo "  the same threshold, everything well: $(k 6581 -e T='{"http_req_failed":["rate<0.1"]}' gate.js)"; summary 'http_req_failed' | sed 's/^/    /'

echo "== E6. exceptions thrown by the script"
echo "  in every other iteration: $(k 6581 -e M=throwsome gate.js)"; summary 'checks\.|iterations\.|http_reqs' | sed 's/^/    /'; echo "    log: $(logs 1 . 200) ($(wc -l < err.txt) lines)"
echo "  in every iteration: $(k 6581 -e M=throw gate.js)"; summary 'checks\.|iterations\.|http_reqs' | sed 's/^/    /'; echo "    log: $(logs 1 . 200) ($(wc -l < err.txt) lines)"
echo "  in every iteration, with the threshold on http_req_failed: $(k 6581 -e M=throw -e T='{"http_req_failed":["rate<0.1"]}' gate.js)"; summary 'http_req_failed' | sed 's/^/    /'
echo "  in every iteration, with a threshold checks rate>0.9: $(k 6581 -e M=throw -e T='{"checks":["rate>0.9"]}' gate.js)"; summary 'checks' | sed 's/^/    /'

echo "== E7. fail() and exec.test.abort()"
echo "  fail() in every iteration: $(k 6581 -e M=fail gate.js)"; summary 'iterations\.' | sed 's/^/    /'; echo "    log: $(logs 1 . 160) ($(wc -l < err.txt) lines)"
echo "  exec.test.abort() after a few iterations: $(k 6581 -e M=abort gate.js)"; summary 'iterations\.' | sed -E 's/: [0-9]+/: (fewer than 20)/; s/^/    /'; echo "    log: $(logs 1 'abort' 160)"

echo "== E8. a script that cannot be loaded"
echo 'export default function () { ' > broken.js
echo "  a syntax error: $(k 6581 broken.js)"; echo "    log: $(logs 1 . 200)"
echo 'export const options = { vus: 1 };' > nodefault.js
echo "  no exported function: $(k 6581 nodefault.js)"; echo "    log: $(logs 1 . 200)"
echo "  a script file that does not exist: $(k 6581 nothere.js)"; echo "    log: $(logs 1 . 200)"

echo "== E9. what is left for the next questions"
echo "  in /tmp/k6a: $(ls $W | grep -v -E 'out.txt|err.txt' | tr '\n' ' ') ; the target still answers: $(curl -s -m 3 http://127.0.0.1:8301/ok)"
