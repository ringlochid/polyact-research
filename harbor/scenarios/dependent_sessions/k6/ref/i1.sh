#!/bin/bash
# I1: the data that setup() hands to the VUs and to teardown(). Directory /tmp/k6i, API port 6611.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6i; kbuild; rm -rf $W; mkdir -p $W; cd $W
con() { sed -E 's/time="[^"]*" //; s/ source=console//; s/^level=info msg=//' err.txt | cut -c1-${1:-250} | sort; }
cat > data.js <<'JS'
// What arrives of the data that setup() returns. X adds a value that JSON cannot hold: fn, nan, inf, bigint, cycle.
export const options = { scenarios: { s: { executor: 'per-vu-iterations', vus: 2, iterations: 2 } } };
class Session { constructor() { this.token = 'abc'; } header() { return 'Bearer ' + this.token; } }
export function setup() {
  const data = { when: new Date(0), session: new Session(), list: [1], map: new Map([['a', 1]]), nothing: undefined, nil: null, count: 0 };
  if (__ENV.X === 'fn') { data.fn = () => 1; }
  if (__ENV.X === 'nan') { data.nan = NaN; }
  if (__ENV.X === 'inf') { data.inf = Infinity; }
  if (__ENV.X === 'bigint') { data.big = 10n; }
  if (__ENV.X === 'cycle') { data.self = data; }
  return data;
}
export default function (data) {
  console.log(`VU ${__VU} iter ${__ITER} got: when is a ${typeof data.when} ${JSON.stringify(data.when)}; session.header is ${typeof data.session.header}; session ${JSON.stringify(data.session)}; map ${JSON.stringify(data.map)}; nothing ${JSON.stringify(data.nothing)}${data.big !== undefined ? '; big is a ' + typeof data.big + ' ' + JSON.stringify(data.big) : ''}; keys ${Object.keys(data).sort()}; count ${data.count}; note ${data.note}; list ${JSON.stringify(data.list)}`);
  data.count += 1; data.note = 'left by VU ' + __VU; data.list[0] = 7; data.list.push('VU' + __VU + '-iter' + __ITER);
}
export function teardown(data) { console.log(`teardown got: count ${data.count}; note ${data.note}; list ${JSON.stringify(data.list)}; when ${JSON.stringify(data.when)}`); }
JS
cat > life.js <<'JS'
// M says what goes wrong: none, noreturn, setupthrow, setupslow, iterthrow, teardownthrow.
import { sleep } from 'k6';
export const options = { vus: 1, iterations: 2, setupTimeout: '1s', teardownTimeout: '1s' };
export function setup() { console.log('setup runs'); if (__ENV.M === 'setupthrow') { throw new Error('setup broke'); } if (__ENV.M === 'setupslow') { sleep(3); } if (__ENV.M === 'noreturn') { return; } return { ok: 1 }; }
export default function (data) { console.log('iteration ' + __ITER + ' got ' + JSON.stringify(data)); if (__ENV.M === 'iterthrow') { throw new Error('iteration broke'); } }
export function teardown(data) { console.log('teardown got ' + JSON.stringify(data)); if (__ENV.M === 'teardownthrow') { throw new Error('teardown broke'); } }
JS

echo "== E1. what arrives (2 VUs, 2 iterations each)"
echo "  $(k 6611 data.js)"; con 380 | sed 's/^/    /'

echo "== E2. values that JSON cannot hold"
for x in fn nan inf bigint cycle; do echo "  with $x in the data: $(k 6611 -e X=$x data.js) ; iterations run: $(grep -c 'got: when' err.txt) ; teardown run: $(grep -c 'teardown got' err.txt)"; echo "    log: $(logs 1 'level=error' 200)$(grep -o -m1 'big is a [a-z]* [0-9"]*' err.txt)"; done

echo "== E3. no data"
echo "  setup() returns nothing: $(k 6611 -e M=noreturn life.js)"; con | sed 's/^/    /'
echo "  --no-setup: $(k 6611 --no-setup life.js)"; con | sed 's/^/    /'
echo "  --no-teardown: $(k 6611 --no-teardown life.js)"; con | sed 's/^/    /'

echo "== E4. something goes wrong"
for m in setupthrow setupslow iterthrow teardownthrow; do echo "  $m: $(k 6611 -e M=$m life.js)"; sed -E 's/time="[^"]*" //; s/ source=console//; s/^level=info msg=//' err.txt | cut -c1-170 | sed 's/^/    /'; done
