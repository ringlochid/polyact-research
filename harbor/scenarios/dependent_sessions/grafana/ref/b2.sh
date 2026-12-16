#!/bin/bash
# B2: the HTTP API of B1 on the dashboards that instance ga provisions from files (the instance, provider and
# files as the first three questions left them). Ids are not printed.
. "$(dirname "$0")/lib.sh"
N=ga; P=3101; DIR=/tmp/$N/dashboards; L="$(dirname "$0")/lib.sh"
restart() { gstop $N; gstart $N $P; }
save() { api $P POST /api/dashboards/db "$1" | sed -E 's/"id":[0-9]+,//; s/"folderUid":"[a-z0-9]{10,}"/"folderUid":"(uid of Team)"/'; }
BODY='"uid": "cpu", "title": "CPU", "schemaVersion": 39, "panels": [{"id": 1, "type": "text", "title": "saved through the API", "gridPos": {"h": 4, "w": 12, "x": 0, "y": 0}}]'
ver() { api $P GET /api/dashboards/uid/$1/versions | js '(d.versions || d).map(v => v.version + " " + JSON.stringify(v.message)).join(" ; ")'; }
team() { api $P GET '/api/search?query=Team&type=dash-folder' | js 'd.filter(x => x.title === "Team").map(x => x.uid).join()'; }

echo "== E1. where this starts"
echo "  provider file:"; sed 's/^/    /' /tmp/$N/provisioning/dashboards/team.yaml
echo "  search: $(list $P)"
echo "  cpu: $(shown $P cpu)"
# A second version for cpu, from its file, so that there is one to restore.
dash cpu "CPU" "second version from the file" > $DIR/cpu-main.json
poll 20 sh -c ". $L; [ \"\$(field $P cpu 'd.dashboard.version')\" = 2 ]"
echo "  cpu-main.json edited once: $(shown $P cpu) ; versions: $(ver cpu)"

echo "== E2. the calls of the previous question on a provisioned dashboard"
echo "  save, current version: $(save "{\"dashboard\": {$BODY, \"version\": 2}}")"
echo "  save, overwrite: true: $(save "{\"dashboard\": {$BODY}, \"overwrite\": true}")"
echo "  restore version 1: $(api $P POST /api/dashboards/uid/cpu/restore '{"version": 1}')"
echo "  delete: $(api $P DELETE /api/dashboards/uid/cpu)"
echo "  a dashboard of my own saved into the provider's folder: $(save "{\"dashboard\": {\"uid\": \"mine\", \"title\": \"Mine\", \"schemaVersion\": 39, \"panels\": []}, \"folderUid\": \"$(team)\"}")"
sleep 12
echo "    after a scan: $(shown $P mine)"
echo "    delete it: $(api $P DELETE /api/dashboards/uid/mine)"

echo "== E3. allowUiUpdates: true in the provider"
provider team Team "allowUiUpdates: true"; restart
echo "  after the restart: $(shown $P cpu)"
echo "  save, overwrite: true, the body without folderUid: $(save "{\"dashboard\": {$BODY}, \"overwrite\": true}")"
echo "    now: $(shown $P cpu)"
echo "  save again with the folderUid of Team: $(save "{\"dashboard\": {$BODY, \"tags\": [\"api\"]}, \"overwrite\": true, \"folderUid\": \"$(team)\"}")"
echo "    now: $(shown $P cpu)"
sleep 12
echo "  after a scan, the file untouched: $(shown $P cpu)"
restart
echo "  after a restart, the file untouched: $(shown $P cpu)"
echo "  restore version 1: $(api $P POST /api/dashboards/uid/cpu/restore '{"version": 1}' | sed -E 's/"id":[0-9]+,//; s/"folderUid":"[a-z0-9]{10,}"/"folderUid":"(uid of Team)"/')"
echo "    now: $(shown $P cpu)"
echo "  delete: $(api $P DELETE /api/dashboards/uid/cpu)"
V=$(field $P cpu 'd.dashboard.version'); dash cpu "CPU" "third version from the file" > $DIR/cpu-main.json
poll 20 sh -c ". $L; [ \"\$(field $P cpu 'd.dashboard.version')\" != \"$V\" ]"
echo "  cpu-main.json edited; after a scan: $(shown $P cpu)"
echo "    versions: $(ver cpu)"

echo "== E4. the folder of the provisioned dashboards deleted through the API (allowUiUpdates off again)"
provider team Team; restart
ID=$(field $P cpu 'd.dashboard.id')
echo "  DELETE /api/folders/(uid of Team): $(api $P DELETE /api/folders/$(team))"
echo "    search right after: $(list $P)"
poll 20 sh -c ". $L; [ -n \"\$(field $P cpu 'd.dashboard.id')\" ]"
echo "    after a scan: $(list $P)"
echo "    cpu: $(shown $P cpu) ; the same id as before: $([ "$(field $P cpu 'd.dashboard.id')" = "$ID" ] && echo yes || echo no)"

echo "== E5. what is left"
echo "  search: $(list $P)"
