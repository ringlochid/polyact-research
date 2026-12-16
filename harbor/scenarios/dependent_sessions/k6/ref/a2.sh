#!/bin/bash
# A2: thresholds on parts of the traffic and on custom metrics, and thresholds that k6 cannot evaluate. Goes on
# with the target and gate.js of A1 in /tmp/k6a.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6a; target $W 8301; cd $W
cat > parts.js <<'JS'
// Two endpoints, tagged by name; four custom metrics, of which "fed" ones get values and "unfed" ones never do.
import http from 'k6/http';
import { check } from 'k6';
import { Counter, Rate, Trend, Gauge } from 'k6/metrics';
export const options = { scenarios: { parts: { executor: 'per-vu-iterations', vus: 2, iterations: 10 } }, thresholds: JSON.parse(__ENV.T || '{}') };
const orders = new Counter('orders_made'), good = new Rate('orders_good'), wait = new Trend('orders_wait'), depth = new Gauge('queue_depth');
const unfedCount = new Counter('unfed_count'), unfedRate = new Rate('unfed_rate'), unfedTrend = new Trend('unfed_trend');
export default function () {
  const a = http.get('http://127.0.0.1:8301/ok', { tags: { name: 'home' } });
  const b = http.get('http://127.0.0.1:8301' + (__ENV.P || '/ok'), { tags: { name: 'order' } });
  check(a, { 'home is 200': (x) => x.status === 200 }, { name: 'home' });
  check(b, { 'order is 200': (x) => x.status === 200 }, { name: 'order' });
  orders.add(1); good.add(b.status === 200); wait.add(b.timings.duration); depth.add(__ITER);
}
JS
t() { echo "  $1 -> $(k 6582 -e T="$2" ${3:+-e P=$3} parts.js)"; summary '✓ [a-z{]|✗ [a-z{]' | grep -v ' is 200' | sed -E 's/(queue_depth[.]*:).*/ (the last value added, with its minimum and maximum)/; s/^/      /'; logs 1 'level=error' 210 | sed 's/^/      log: /'; }

echo "== E1. thresholds on a part of the traffic that is there"
t 'http_req_duration{name:order} p(95)<1000, all well' '{"http_req_duration{name:order}":["p(95)<1000"]}'
t 'http_req_failed{name:order} rate<0.1, every 4th order a 503' '{"http_req_failed{name:order}":["rate<0.1"]}' /flaky/4
t 'http_req_failed{name:home} rate<0.1, every 4th order a 503' '{"http_req_failed{name:home}":["rate<0.1"]}' /flaky/4
t 'checks{name:order} rate>0.9, every 4th order a 503' '{"checks{name:order}":["rate>0.9"]}' /flaky/4

echo "== E2. thresholds on a part that the run never produces"
t 'http_req_duration{name:checkout} p(95)<1 (no request has that tag value)' '{"http_req_duration{name:checkout}":["p(95)<1"]}'
t 'http_req_failed{name:checkout} rate<0.01, every order a 503' '{"http_req_failed{name:checkout}":["rate<0.01"]}' /status/503
t 'checks{name:checkout} rate>0.99' '{"checks{name:checkout}":["rate>0.99"]}'
t 'http_reqs{name:checkout} count>0' '{"http_reqs{name:checkout}":["count>0"]}'
t 'http_req_duration{nmae:order} p(95)<1 (the tag name mistyped)' '{"http_req_duration{nmae:order}":["p(95)<1"]}'

echo "== E3. custom metrics, fed and never fed"
t 'orders_made count>=20, orders_good rate>0.9, orders_wait p(95)<1000, queue_depth value<100' '{"orders_made":["count>=20"],"orders_good":["rate>0.9"],"orders_wait":["p(95)<1000"],"queue_depth":["value<100"]}'
t 'orders_good rate>0.9, every 4th order a 503' '{"orders_good":["rate>0.9"]}' /flaky/4
t 'unfed_rate rate>0.99 (declared, never fed)' '{"unfed_rate":["rate>0.99"]}'
t 'unfed_trend p(95)<1 (declared, never fed)' '{"unfed_trend":["p(95)<1"]}'
t 'unfed_count count>0 (declared, never fed)' '{"unfed_count":["count>0"]}'
t 'unfed_count count<1 (declared, never fed)' '{"unfed_count":["count<1"]}'

echo "== E4. a metric that does not exist, and thresholds that cannot be evaluated"
t 'orders_mad count>0 (no such metric)' '{"orders_mad":["count>0"]}'
t 'http_req_duration p95<100 (not a valid expression)' '{"http_req_duration":["p95<100"]}'
t 'http_req_duration p(95)<abc' '{"http_req_duration":["p(95)<abc"]}'
t 'http_reqs p(95)<100 (a counter has no percentiles)' '{"http_reqs":["p(95)<100"]}'
t 'orders_good count>5 (a rate has no count)' '{"orders_good":["count>5"]}'

echo "== E4b. checks with regular expressions from the browser tests, and a threshold on checks"
cat > rx.js <<'JS'
// The bodies are given in the script: a good one and one with a control character (BEL).
import { check } from 'k6';
export const options = { iterations: 1, vus: 1, thresholds: { checks: ['rate==1'] } };
const good = 'Köln 2026-12', bad = 'Köln\u0007 2026-12';
export default function () {
  for (const [label, body] of [['good', good], ['bad', bad]]) {
    const city = body.split(' ')[0].replace('\u0007', '');
    console.log(label + ': /^\\p{L}+$/u.test(city) = ' + /^\p{L}+$/u.test(city) + ' ; !/\\p{Cc}/u.test(body) = ' + !/\p{Cc}/u.test(body));
    check(body, {
      ['city in letters (' + label + ')']: () => /^\p{L}+$/u.test(city),
      ['no control characters (' + label + ')']: (b) => !/\p{Cc}/u.test(b),
    });
  }
  try { console.log('named group: ' + good.match(/(?<y>\d{4})-(?<m>\d{2})/).groups.m); } catch (e) { console.log('named group: ' + e); }
  check(good, { 'month by a named group (good)': (b) => b.match(/(?<y>\d{4})-(?<m>\d{2})/).groups.m === '12' });
  console.log('after the named-group check');
}
JS
echo "  rx.js -> $(k 6582 rx.js)"
summary '✓|✗' | sed 's/^/      /'
logs 9 'msg=' 230 | sed -E 's/ source=console//; s/^/      log: /'

echo "== E5. --no-thresholds"
echo "  http_req_failed{name:order} rate<0.1, every 4th order a 503, with --no-thresholds -> $(k 6582 --no-thresholds -e T='{"http_req_failed{name:order}":["rate<0.1"]}' -e P=/flaky/4 parts.js)"; summary 'http_req_failed' | sed 's/^/      /'
echo "  orders_mad count>0 (no such metric), with --no-thresholds -> $(k 6582 --no-thresholds -e T='{"orders_mad":["count>0"]}' parts.js)"; logs 1 'level=error' 200 | sed 's/^/      log: /'

echo "== E4c. the smoke script that picks one endpoint per iteration with Math.random(), and randomSeed(7) from k6"
for where in top default; do
cat > pick-$where.js <<JS
// Each iteration requests one of four endpoints, picked with Math.random(); randomSeed(7) at the top of the script
// (top) or as the first line of the default function (default). A threshold on each endpoint.
import http from 'k6/http';
import { randomSeed } from 'k6';
$( [ $where = top ] && echo 'randomSeed(7);' )
const eps = ['/a', '/b', '/c', '/d'];
export const options = { scenarios: { s: { executor: 'per-vu-iterations', vus: Number(__ENV.V || 1), iterations: 6 } },
  thresholds: { 'http_reqs{name:/a}': ['count>0'], 'http_reqs{name:/b}': ['count>0'], 'http_reqs{name:/c}': ['count>0'], 'http_reqs{name:/d}': ['count>0'] } };
export default function () {
  $( [ $where = default ] && echo 'randomSeed(7);' )
  const e = eps[Math.floor(Math.random() * eps.length)];
  console.log('VU ' + __VU + ' iteration ' + __ITER + ' requests ' + e);
  http.get('http://127.0.0.1:8301' + e, { tags: { name: e } });
}
JS
done
picks() { sed -E 's/time="[^"]*" //' err.txt | grep -o 'VU [0-9]* iteration [0-9]* requests /[a-d]' | sort -t' ' -k2,2n -k4,4n | sed -E 's/VU ([0-9]+) iteration [0-9]+ requests /\1:/' | tr '\n' ' '; }
echo "  randomSeed(7) at the top of the script, 1 VU, 6 iterations, three runs:"
seqs=""; for r in 1 2 3; do x="$(k 6583 pick-top.js)"; p="$(picks)"; seqs="$seqs|$p"; echo "    top run $r: $x | requests (VU:endpoint): $p"; done
echo "    the three runs requested the same endpoints in the same order: $( [ $(echo "$seqs" | tr '|' '\n' | grep -v '^$' | sort -u | wc -l) = 1 ] && echo yes || echo no)"
echo "  randomSeed(7) as the first line of the default function, 1 VU, 6 iterations, two runs:"
for r in 1 2; do echo "    run $r: $(k 6583 pick-default.js) | requests (VU:endpoint): $(picks)"; done
summary 'http_reqs\{name' | sed 's/^/      /'
echo "  the same with 3 VUs: $(k 6583 -e V=3 pick-default.js) | requests (VU:endpoint): $(picks)"

echo "== E6. what is left for the next question"
echo "  in /tmp/k6a: $(ls $W | grep -v -E 'out.txt|err.txt' | tr '\n' ' ')"
