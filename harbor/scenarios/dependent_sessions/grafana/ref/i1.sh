#!/bin/bash
# I1: annotations written and read back through the HTTP API. An instance of its own, gi (port 3104).
. "$(dirname "$0")/lib.sh"
N=gi; P=3104
rm -rf /tmp/$N; gstart $N $P
T=1764547200000   # 2025-12-01 00:00:00 UTC, in milliseconds; every time below is this plus minutes
at() { echo $(( T + $1 * 60000 )); }
add() { api $P POST /api/annotations "$1"; }
q() { api $P GET "/api/annotations$1" | js 'd.map ? d.length + (d.length ? ": " + d.map(a => a.text).join(", ") : "") : JSON.stringify(d)'; }
api $P POST /api/dashboards/db '{"dashboard": {"uid": "svc", "title": "Service", "schemaVersion": 39, "panels": [{"id": 1, "type": "text", "title": "p", "gridPos": {"h": 4, "w": 12, "x": 0, "y": 0}}]}}' > /dev/null

echo "== E1. writing"
echo "  no dashboard (an annotation of the organisation): $(add "{\"time\": $(at 0), \"tags\": [\"deploy\", \"api\"], \"text\": \"deploy api\"}")"
echo "  on a dashboard and panel: $(add "{\"dashboardUID\": \"svc\", \"panelId\": 1, \"time\": $(at 10), \"tags\": [\"deploy\", \"web\"], \"text\": \"deploy web\"}")"
echo "  a region, 20 to 30 minutes: $(add "{\"dashboardUID\": \"svc\", \"time\": $(at 20), \"timeEnd\": $(at 30), \"tags\": [\"deploy\", \"db\"], \"text\": \"migration\"}")"
echo "  a region whose timeEnd is before its time (50, then 40): $(add "{\"time\": $(at 50), \"timeEnd\": $(at 40), \"tags\": [\"deploy\"], \"text\": \"backwards\"}")"
echo "    stored as: $(api $P GET '/api/annotations?tags=deploy' | js 'd.filter(a => a.text === "backwards").map(a => "time +" + (a.time - '$T') / 60000 + " min, timeEnd +" + (a.timeEnd - '$T') / 60000 + " min").join()')"
echo "  without text: $(add "{\"time\": $(at 60), \"tags\": [\"deploy\"]}")"
echo "  without time: $(add "{\"tags\": [\"note\"], \"text\": \"no time given\"}" | cut -c1-60) ; stored with the time of the call: $(api $P GET '/api/annotations?tags=note' | js 'Math.abs(d[0].time - Date.now()) < 600000')"
echo "  a dashboardUID that does not exist: $(add "{\"dashboardUID\": \"nope\", \"time\": $(at 70), \"text\": \"ghost\"}")"

echo "== E2. reading back"
echo "  no parameters: $(q '')"
echo "  from/to around the first hour of the day: $(q "?from=$(at -1)&to=$(at 61)")"
echo "  from/to 25 to 26 minutes (inside the region): $(q "?from=$(at 25)&to=$(at 26)")"
echo "  from/to 31 to 39 minutes (between things): $(q "?from=$(at 31)&to=$(at 39)")"
echo "  tags=deploy&tags=api: $(q '?tags=deploy&tags=api')"
echo "  tags=deploy&tags=api&matchAny=true: $(q '?tags=deploy&tags=api&matchAny=true')"
echo "  tags=deploy,api (one parameter): $(q '?tags=deploy,api')"
echo "  dashboardUID=svc: $(q '?dashboardUID=svc')"
echo "  dashboardUID=svc&panelId=1: $(q '?dashboardUID=svc&panelId=1')"
echo "  dashboardUID=nope: $(q '?dashboardUID=nope')"
echo "  /api/annotations/tags: $(api $P GET /api/annotations/tags | js 'd.result.tags.map(t => t.tag + ":" + t.count).join(" ")')"

echo "== E3. many annotations"
for i in $(seq 1 120); do curl -s -m 10 -u admin:admin -X POST -H 'Content-Type: application/json' -d "{\"time\": $(at $((100 + i))), \"tags\": [\"bulk\"], \"text\": \"bulk $i\"}" -o /dev/null http://127.0.0.1:$P/api/annotations; done
count() { api $P GET "/api/annotations$1" | js 'd.length + " (first \"" + d[0].text + "\", last \"" + d[d.length - 1].text + "\")"'; }
echo "  120 annotations with the tag bulk written (bulk 1 the oldest, bulk 120 the newest)."
echo "  tags=bulk: $(count '?tags=bulk')"
echo "  tags=bulk&limit=500: $(count '?tags=bulk&limit=500')"
echo "  tags=bulk&limit=0: $(count '?tags=bulk&limit=0')"
echo "  no parameters: $(count '')"
echo "  the tag count says: $(api $P GET '/api/annotations/tags?tag=bulk' | js 'd.result.tags.map(t => t.tag + ":" + t.count).join(" ")')"

echo "  limit=-1, no other parameter: $(count '?limit=-1')"

echo "  130 annotations with the same time, written one after the other (release 1 first, release 130 last):"
for i in $(seq 1 130); do curl -s -m 10 -u admin:admin -X POST -H 'Content-Type: application/json' -d "{\"time\": $(at 300), \"tags\": [\"release\"], \"text\": \"release $i\"}" -o /dev/null http://127.0.0.1:$P/api/annotations; done
echo "  tags=release: $(count '?tags=release')"
echo "  tags=release&limit=500: $(count '?tags=release&limit=500')"

echo "== E4. changing"
ID=$(api $P GET '/api/annotations?tags=api' | js 'd[0].id')
one() { api $P GET "/api/annotations/$ID" | js 'JSON.stringify({text: d.text, tags: d.tags, time: (d.time - '$T') / 60000, timeEnd: (d.timeEnd - '$T') / 60000})'; }
echo "  before: $(one)"
echo "  PATCH with only text: $(api $P PATCH /api/annotations/$ID '{"text": "deploy api v2"}') -> $(one)"
echo "  PUT with only text: $(api $P PUT /api/annotations/$ID '{"text": "deploy api v3"}') -> $(one)"

echo "== E5. the dashboard deleted"
echo "  before: dashboardUID=svc: $(q '?dashboardUID=svc') ; tags=deploy: $(q '?tags=deploy')"
echo "  DELETE /api/dashboards/uid/svc: $(api $P DELETE /api/dashboards/uid/svc | cut -c1-60)"
echo "  after: tags=deploy: $(q '?tags=deploy') ; dashboardUID=svc: $(q '?dashboardUID=svc')"
api $P POST /api/dashboards/db '{"dashboard": {"uid": "svc", "title": "Service", "schemaVersion": 39, "panels": []}}' > /dev/null
echo "  a dashboard saved again with the uid svc: dashboardUID=svc: $(q '?dashboardUID=svc')"
gstop $N
