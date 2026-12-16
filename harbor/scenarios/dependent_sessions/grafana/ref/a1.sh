#!/bin/bash
# A1: dashboards provisioned from files: what a file's life does to its dashboard. Instance ga (port 3101), files in
# /tmp/ga/dashboards; the later scripts go on with the instance and the files. Ids are not printed (the order in
# which the first files are loaded is not the same from run to run); the script says whether an id changed.
. "$(dirname "$0")/lib.sh"
N=ga; P=3101; DIR=/tmp/$N/dashboards; L="$(dirname "$0")/lib.sh"
is() { poll 15 sh -c ". $L; [ \"\$(field $P $1 '$2')\" = \"$3\" ]"; }
sameid() { [ "$(field $P cpu 'd.dashboard.id')" = "$ID" ] && echo yes || echo no; }
rm -rf /tmp/$N; gconf $N $P; mkdir -p $DIR
provider team Team
dash cpu "CPU" > $DIR/cpu.json; dash mem "Memory" > $DIR/mem.json; dash "" "Network" > $DIR/net.json
gstart $N $P

echo "== E1. the instance, the provider and the files"
echo "  provider file /tmp/ga/provisioning/dashboards/team.yaml:"; sed 's/^/    /' /tmp/$N/provisioning/dashboards/team.yaml
echo "  files: $(ls $DIR | tr '\n' ' ')"
echo "  search: $(list $P)"
echo "  cpu: $(shown $P cpu)"
echo "  log: $(glog $N 'provision dashboards' 2 | tr '\n' ' ')"
ID=$(field $P cpu 'd.dashboard.id')

echo "== E2. what the API may do to a provisioned dashboard"
echo "  save (POST /api/dashboards/db, overwrite): $(api $P POST /api/dashboards/db '{"dashboard": {"uid": "cpu", "title": "CPU", "schemaVersion": 39, "panels": []}, "overwrite": true}')"
echo "  delete (DELETE /api/dashboards/uid/cpu): $(api $P DELETE /api/dashboards/uid/cpu)"

echo "== E3. the file edited"
dash cpu "CPU" "edited once" > $DIR/cpu.json; is cpu d.dashboard.version 2
echo "  after the next scan: $(shown $P cpu) ; the same id as before: $(sameid)"
echo "  versions: $(api $P GET /api/dashboards/uid/cpu/versions | js '(d.versions || d).map(v => v.version + " " + JSON.stringify(v.message) + " by " + v.createdBy).join(" ; ")')"

echo "== E4. a file that is not whole when the scan reads it"
head -c 60 $DIR/cpu.json > /tmp/$N/part; cp /tmp/$N/part $DIR/cpu.json
poll 15 grep -q 'failed to load dashboard from' /tmp/$N/grafana.log
echo "  cpu.json cut to 60 bytes; after the next scan: $(shown $P cpu)"
echo "  log: $(glog $N 'failed to load dashboard' 1)"
: > $DIR/cpu.json; poll 15 grep -q 'error=EOF' /tmp/$N/grafana.log
echo "  cpu.json empty; after the next scan: $(shown $P cpu)"
echo "  log: $(glog $N 'failed to load dashboard' 1)"
dash cpu "CPU" "edited twice" > $DIR/cpu.json; is cpu d.dashboard.version 3
echo "  cpu.json whole again: $(shown $P cpu) ; the same id as before: $(sameid)"

echo "  a file without any read permission (mode 000), new: $(dash io "IO" > $DIR/io.json; chmod 000 $DIR/io.json; poll 25 sh -c ". $L; [ -n \"\$(field $P io 'd.dashboard.id')\" ]"; ls -l $DIR/io.json | cut -c1-10) ; after a scan: $(shown $P io) ; Grafana runs as: $(ps -o user= -p $(gpid $N))"
rm -f $DIR/io.json; poll 25 sh -c ". $L; [ -z \"\$(field $P io 'd.dashboard.id')\" ]"

echo "== E5. a copy that keeps an old modification time"
dash cpu "CPU" "from an old copy" > /tmp/$N/old.json; touch -d '2020-01-01 00:00:00' /tmp/$N/old.json; cp -p /tmp/$N/old.json $DIR/cpu.json
is cpu d.dashboard.version 4
echo "  cp -p of a file dated 2020 over cpu.json: $(shown $P cpu)"

echo "== E6. the file renamed, its content unchanged"
echo "  before: $(shown $P cpu)"
mv $DIR/cpu.json $DIR/cpu-main.json; is cpu d.meta.provisionedExternalId cpu-main.json
echo "  cpu.json renamed to cpu-main.json; after the next scan: $(shown $P cpu) ; the same id as before: $(sameid)"
echo "  versions: $(api $P GET /api/dashboards/uid/cpu/versions | js '(d.versions || d).map(v => v.version + " " + JSON.stringify(v.message)).join(" ; ")')"

echo "== E7. a file without a uid"
NET() { api $P GET '/api/search?query=Network' | js 'd.map(x => x.uid).join(" ")'; }
U1=$(NET); echo "  net.json has no uid; its dashboard got one: $([ -n "$U1" ] && echo '(generated uid 1)')"
mv $DIR/net.json $DIR/network.json
poll 15 sh -c ". $L; U=\"\$(api $P GET '/api/search?query=Network' | js 'd.map(x => x.uid).join(\" \")')\"; [ -n \"\$U\" ] && [ \"\$U\" != \"$U1\" ]"
U2=$(NET); echo "  net.json renamed to network.json; after the next scan it has: $([ -n "$U2" ] && echo '(generated uid 2)') ; the same uid as before: $([ "$U1" = "$U2" ] && echo yes || echo no)"
echo "  the old address /api/dashboards/uid/(generated uid 1): $(api $P GET /api/dashboards/uid/$U1)"

echo "== E8. the file removed"
rm $DIR/network.json
poll 15 sh -c ". $L; [ -z \"\$(api $P GET '/api/search?query=Network' | js 'd.map(x => x.uid).join()')\" ]"
echo "  network.json removed; after the next scan: search: $(list $P)"
dash disk "Disk" > $DIR/disk.json; poll 15 sh -c ". $L; [ -n \"\$(field $P disk 'd.dashboard.id')\" ]"
gstop $N; rm $DIR/disk.json; gstart $N $P
echo "  disk.json added, then removed while the server was stopped; after the start: $(api $P GET /api/dashboards/uid/disk)"

echo "== E9. what is left for the next questions"
echo "  files: $(ls $DIR | tr '\n' ' ')"
echo "  search: $(list $P)"
echo "  cpu: $(shown $P cpu)"
echo "  mem: $(shown $P mem)"
