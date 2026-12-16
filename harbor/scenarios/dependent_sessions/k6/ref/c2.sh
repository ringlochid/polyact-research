#!/bin/bash
# C2: pause, resume and scale. Goes on with watch.js in /tmp/k6c (API port 6602).
. "$(dirname "$0")/lib.sh"
W=/tmp/k6c; cd $W; A=127.0.0.1:6602
kc() { $K "$@" --address $A 2>&1 | sed -E 's/time="[^"]*" //' | tr '\n' ' ' | sed -E 's/[[:space:]]+/ /g' | cut -c1-240; echo " [exit ${PIPESTATUS[0]}]"; }
bg() { rm -f code; ( $K run --quiet --no-color --address $A "$@" watch.js > out.txt 2> err.txt; echo $? > code ) & sleep ${WAIT:-2}; }
st() { curl -s -m 3 http://$A/v1/status | python3 -c 'import json, sys; a = json.load(sys.stdin)["data"]["attributes"]; print(", ".join("%s %s" % (k, str(a[k]).lower()) for k in ("paused", "running", "vus", "vus-max", "stopped")))'; }
stop() { curl -s -m 3 -X PATCH -d '{"data":{"type":"status","id":"default","attributes":{"stopped":true}}}' http://$A/v1/status > /dev/null; for i in $(seq 1 100); do [ -e code ] && return 0; sleep 0.2; done; }
beats() { curl -s -m 3 http://$A/v1/metrics/beats | python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["attributes"]["sample"]["count"])'; }

echo "== E1. an ordinary executor (constant VUs: 2 VUs for 12 s), running"
bg
echo "  status: $(st)"
echo "  k6 pause: $(kc pause)"
echo "  k6 resume: $(kc resume)"
echo "  k6 scale --vus 4: $(kc scale --vus 4)"
echo "  k6 scale --max 6: $(kc scale --max 6)"
echo "  status afterwards: $(st)"
stop

echo "== E2. a ramping executor (stages 5s to 4 VUs, 5s to 0), running"
bg -e O='{"stages": [{"duration": "5s", "target": 4}, {"duration": "5s", "target": 0}]}'
echo "  k6 pause: $(kc pause)"
echo "  k6 scale --vus 2: $(kc scale --vus 2)"
stop

echo "== E3. the same constant test started with --paused"
WAIT=1.5 bg --paused
echo "  status: $(st)"
B1=$(beats 2>/dev/null); sleep 1; echo "  beats counted while it waits: $(beats 2>/dev/null || echo none) (a second earlier: ${B1:-none})"
echo "  k6 scale --vus 1 while it waits: $(kc scale --vus 1)"
echo "  k6 resume: $(kc resume)"
sleep 1; echo "  status a second later: $(st)"
echo "  k6 pause now: $(kc pause)"
echo "  k6 resume again: $(kc resume)"
echo "  status: $(st)"
stop; echo "  (stopped through the API; exit status $(cat code))"

echo "== E4. the externally-controlled executor (vus 1, maxVUs 5, 12 s)"
bg -e O='{"scenarios": {"ext": {"executor": "externally-controlled", "vus": 1, "maxVUs": 5, "duration": "12s"}}}'
echo "  status: $(st)"
echo "  k6 scale --vus 3: $(kc scale --vus 3)"
echo "  k6 scale --vus 9: $(kc scale --vus 9)"
echo "  k6 scale --vus 4 --max 8: $(kc scale --vus 4 --max 8)"
echo "  k6 pause: $(kc pause)"
B1=$(beats); sleep 1.2; B2=$(beats); echo "  while paused, beats counted over 1.2 s: $([ "$B1" = "$B2" ] && echo none || echo some) ; status: $(st)"
echo "  k6 resume: $(kc resume)"
B1=$(beats); sleep 1.2; B2=$(beats); echo "  after the resume, beats counted over 1.2 s: $([ "$B1" = "$B2" ] && echo none || echo some)"
echo "  k6 scale --vus 0: $(kc scale --vus 0)"
stop; echo "  (stopped through the API; exit status $(cat code))"
