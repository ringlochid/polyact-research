#!/bin/bash
# B1: what a run leaves behind: --out json, --out csv, --summary-export, handleSummary(). Directory /tmp/k6b, its own
# target on port 8302, API ports 6591 to 6599; nothing of /tmp/k6a is used.
. "$(dirname "$0")/lib.sh"
W=/tmp/k6b; kbuild; rm -rf $W; mkdir -p $W; target $W 8302; cd $W
cat > plain.js <<'JS'
import http from 'k6/http';
import { check } from 'k6';
export const options = { vus: 2, iterations: 10 };
export default function () { const r = http.get('http://127.0.0.1:8302/ok'); check(r, { 'is 200': (x) => x.status === 200 }); }
JS
cat > hs.js <<'JS'
// H says what handleSummary() does: both (text and a file), fileonly, throw, baddir, nothing.
import http from 'k6/http';
export const options = { vus: 1, iterations: 5 };
export default function () { http.get('http://127.0.0.1:8302/ok'); }
export function handleSummary(data) {
  if (__ENV.H === 'throw') { throw new Error('summary broke'); }
  if (__ENV.H === 'fileonly') { return { 'hs.json': JSON.stringify({ requests: data.metrics.http_reqs.values.count }) }; }
  if (__ENV.H === 'baddir') { return { 'nodir/hs.json': 'x', stdout: 'text from handleSummary\n' }; }
  if (__ENV.H === 'nothing') { return; }
  return { stdout: 'text from handleSummary: ' + data.metrics.http_reqs.values.count + ' requests\n', 'hs.json': JSON.stringify({ keys: Object.keys(data).sort() }) };
}
JS

echo "== E1. a plain run with every output"
echo "  --out json=o.json --out csv=o.csv --summary-export=se.json: $(k 6591 --out json=o.json --out csv=o.csv --summary-export=se.json plain.js)"
echo "  files: $(ls o.json o.csv se.json | tr '\n' ' ')"
python3 - <<'PY'
import json, collections
lines = [json.loads(l) for l in open('o.json')]
print("  o.json: one JSON object per line; types:", dict(sorted(collections.Counter(l['type'] for l in lines).items())).keys().__len__(), "kinds:", sorted(set(l['type'] for l in lines)))
m = [l for l in lines if l['type'] == 'Metric' and l['metric'] == 'http_reqs'][0]
p = [l for l in lines if l['type'] == 'Point' and l['metric'] == 'http_reqs'][0]
p['data']['time'] = '(time)'
print("  a Metric line:", json.dumps(m)[:230])
print("  a Point line: ", json.dumps(p)[:330])
print("  Point lines of http_reqs:", sum(1 for l in lines if l['type'] == 'Point' and l['metric'] == 'http_reqs'), "(the run made 10 requests)")
se = json.load(open('se.json'))
print("  se.json: keys", sorted(se.keys()), "; metrics:", len(se['metrics']), "; http_reqs:", {k: (v if k == 'count' else '(a rate)') for k, v in sorted(se['metrics']['http_reqs'].items())}, "; checks in root_group:", {k: {'passes': v['passes'], 'fails': v['fails']} for k, v in se['root_group']['checks'].items()})
PY
echo "  o.csv: header: $(head -1 o.csv | cut -c1-150) ; rows for http_reqs: $(grep -c '^http_reqs,' o.csv)"
echo "  the summary on standard output begins: $(grep -m1 -E 'checks|is 200' out.txt | sed -E 's/[[:space:]]+/ /g')"

echo "== E2. a name that ends in .gz"
echo "  --out json=o.json.gz --out csv=o.csv.gz: $(k 6591 --out json=o.json.gz --out csv=o.csv.gz plain.js) ; $(gzip -t o.json.gz && echo 'o.json.gz is a gzip file') with $(zcat o.json.gz | wc -l) lines ; $(gzip -t o.csv.gz && echo 'o.csv.gz is a gzip file') with $(zcat o.csv.gz | grep -c '^http_reqs,') http_reqs rows"

echo "== E3. an output that cannot be written"
B=$(curl -s http://127.0.0.1:8302/count)
echo "  --out json=nodir/o.json: $(k 6591 --out json=nodir/o.json plain.js)"; echo "    log: $(logs 1)"; echo "    standard output: $(wc -c < out.txt) bytes"
echo "  --summary-export=nodir/se.json: $(k 6591 --summary-export=nodir/se.json plain.js)"; echo "    log: $(logs 1 'level=error')"; echo "    summary printed: $(grep -c 'http_reqs' out.txt) line(s) with http_reqs"

echo "== E3b. numbers formatted for people in handleSummary()"
cat > fmt.js <<'JS'
import http from 'k6/http';
export const options = { iterations: 20, vus: 1 };
export default function () { http.get('http://127.0.0.1:8302/ok'); }
export function handleSummary(data) {
  const n = data.metrics.http_reqs.values.count, month = n * 8640;
  const out = { 'chat.txt': 'requests: ' + n + ', a month at this rate: ' + month.toLocaleString() + ' (' + (month / 1000).toLocaleString() + ' thousand)\n' };
  if (__ENV.INTL) { out['chat.txt'] += 'as en-US: ' + new Intl.NumberFormat('en-US').format(month) + '\n'; }
  return out;
}
JS
rm -f chat.txt; echo "  with toLocaleString(): $(k 6592 fmt.js) ; chat.txt: $(cat chat.txt)"
rm -f chat.txt; echo "  with Intl.NumberFormat as well: $(k 6592 -e INTL=1 fmt.js) ; chat.txt: $(cat chat.txt 2>/dev/null || echo 'not written') ; standard output: $(grep -c 'http_reqs' out.txt) line(s) with http_reqs"
echo "    log: $(logs 1 . 260)"

echo "== E4. handleSummary()"
rm -f hs.json; echo "  returns text for stdout and a file: $(k 6591 -e H=both hs.js) ; standard output: [$(cat out.txt | tr '\n' ' ')] ; hs.json: $(cat hs.json)"
rm -f hs.json; echo "  returns only a file: $(k 6591 -e H=fileonly hs.js) ; standard output: $(wc -c < out.txt) bytes ; hs.json: $(cat hs.json)"
echo "  returns nothing: $(k 6591 -e H=nothing hs.js) ; standard output: the built-in summary, with $(grep -c 'http_reqs' out.txt) line(s) with http_reqs ; log lines: $(wc -l < err.txt)"
echo "  throws: $(k 6591 -e H=throw hs.js) ; standard output: $(wc -l < out.txt) lines, with the built-in summary: $(grep -c 'http_reqs' out.txt) line(s) with http_reqs"; echo "    log: $(logs 1 . 200)"
echo "  names a file in a directory that does not exist: $(k 6591 -e H=baddir hs.js) ; standard output: [$(cat out.txt | tr '\n' ' ')]"; echo "    log: $(logs 1 . 260)"
rm -f se2.json hs.json; echo "  with --summary-export=se2.json as well: $(k 6591 --summary-export=se2.json -e H=both hs.js) ; files: $(ls se2.json hs.json 2>&1 | tr '\n' ' ')"
echo "  with --no-summary: $(rm -f hs.json; k 6591 --no-summary -e H=both hs.js) ; standard output: $(wc -c < out.txt) bytes ; hs.json: $(ls hs.json 2>/dev/null || echo 'not written')"
pkill -f "node $W/target.js"
