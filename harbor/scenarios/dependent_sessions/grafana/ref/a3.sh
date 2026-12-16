#!/bin/bash
# A3: the provider's configuration changed while its dashboards are in place. Goes on with instance ga and the
# dashboards the first two questions left. Every change of the provider file is followed by a restart. Ids are
# not printed (they depend on what the second question did to cpu); the script says whether an id changed.
. "$(dirname "$0")/lib.sh"
N=ga; P=3101; DIR=/tmp/$N/dashboards; L="$(dirname "$0")/lib.sh"
both() { echo "    cpu: $(shown $P cpu)"; echo "    mem: $(shown $P mem)"; }
restart() { gstop $N; gstart $N $P; }
versions() { api $P GET /api/dashboards/uid/$1/versions | js '(d.versions || d).map(v => v.version + " " + JSON.stringify(v.message)).join(" ; ")'; }
same() { echo "cpu $([ "$(field $P cpu 'd.dashboard.id')" = "$IDC" ] && echo yes || echo no), mem $([ "$(field $P mem 'd.dashboard.id')" = "$IDM" ] && echo yes || echo no)"; }

echo "== E1. where this starts (provider team, folder Team)"
echo "  files: $(ls $DIR | tr '\n' ' ')"; echo "  search: $(list $P)"
echo "    mem: $(shown $P mem)"
# One more version for mem, so that there is a history to lose.
V=$(field $P mem 'd.dashboard.version'); dash mem "Memory" "second edit" > $DIR/mem.json
poll 60 sh -c ". $L; [ \"\$(field $P mem 'd.dashboard.version')\" != \"$V\" ]"
echo "  mem.json edited once more: $(shown $P mem)"
echo "    versions of mem: $(versions mem)"
IDM=$(field $P mem 'd.dashboard.id'); IDC=$(field $P cpu 'd.dashboard.id')

echo "== E2. the provider renamed (name: team -> platform), nothing else"
provider platform Team; restart
echo "  after the restart:"; both; echo "    search: $(list $P)"
echo "    the same ids as before: $(same)"
echo "    versions of mem: $(versions mem)"
IDM=$(field $P mem 'd.dashboard.id'); IDC=$(field $P cpu 'd.dashboard.id')

F2="Platform & SRE – shared dashboards (do not edit)"
echo "== E3. the provider's folder changed (folder: Team -> $F2)"
provider platform "\"$F2\""; restart
echo "  after the restart:"; both; echo "    search: $(list $P)"
dash cpu "CPU" "edited after the folder change" > $DIR/cpu-main.json
echo "    the folders' addresses: $(api $P GET '/api/search?type=dash-folder' | js 'd.map(x => JSON.stringify(x.title) + " => " + x.url.replace(/\/f\/[a-z0-9]+\//, "/f/<uid>/")).join(" | ")')"
poll 20 sh -c ". $L; [ \"\$(field $P cpu 'd.meta.folderTitle')\" = \"$F2\" ]"
echo "  cpu-main.json edited; after a scan:"; both; echo "    search: $(list $P)"
echo "    the same ids as before the folder change: $(same)"

echo "== E4. disableDeletion: true, then a file removed"
provider platform "\"$F2\"" "disableDeletion: true"; restart
dash disk "Disk" > $DIR/disk.json; poll 20 sh -c ". $L; [ -n \"\$(field $P disk 'd.dashboard.id')\" ]"
echo "  disk.json added: $(shown $P disk)"
rm $DIR/disk.json; poll 20 sh -c ". $L; [ \"\$(field $P disk 'd.meta.provisioned')\" = false ]"
echo "  disk.json removed; after a scan: $(shown $P disk)"
echo "  delete through the API now: $(api $P DELETE /api/dashboards/uid/disk)"

echo "== E5. the path changed to a directory that does not exist yet"
provider platform "\"$F2\"" "" /tmp/$N/moved; restart
echo "  after the restart:"; both
mkdir /tmp/$N/moved; poll 20 sh -c ". $L; [ -z \"\$(field $P cpu 'd.dashboard.id')\" ]"
echo "  the directory created, empty; after a scan: cpu: $(api $P GET /api/dashboards/uid/cpu) ; search: $(list $P)"
cp $DIR/*.json /tmp/$N/moved/; poll 20 sh -c ". $L; [ -n \"\$(field $P cpu 'd.dashboard.id')\" ] && [ -n \"\$(field $P mem 'd.dashboard.id')\" ]"
echo "  the files copied into it; after a scan:"; both
echo "    the same ids as before the path change: $(same)"

echo "== E6. the path a symbolic link that a deploy switches to another directory with the same files"
mkdir -p /tmp/$N/rel1 /tmp/$N/rel2; cp /tmp/$N/moved/*.json /tmp/$N/rel1/; cp /tmp/$N/moved/*.json /tmp/$N/rel2/; ln -sfn /tmp/$N/rel1 /tmp/$N/current
provider platform "\"$F2\"" "" /tmp/$N/current; restart
poll 20 sh -c ". $L; [ -n \"\$(field $P cpu 'd.dashboard.id')\" ] && [ -n \"\$(field $P mem 'd.dashboard.id')\" ]"
echo "  path /tmp/ga/current, a link to rel1 (the same files as before); after the restart:"; both
dash cpu "CPU" "edited in rel1" > /tmp/$N/rel1/cpu-main.json; cp /tmp/$N/rel1/cpu-main.json /tmp/$N/rel2/cpu-main.json
poll 25 sh -c ". $L; [ \"\$(field $P cpu 'd.dashboard.panels[0].title')\" = 'edited in rel1' ]"
IDC=$(field $P cpu 'd.dashboard.id'); IDM=$(field $P mem 'd.dashboard.id')
echo "  cpu-main.json edited in rel1 (and the same file put into rel2); after a scan:"; both
echo "    versions of cpu: $(versions cpu)"
ln -sfn /tmp/$N/rel2 /tmp/$N/current.new && mv -T /tmp/$N/current.new /tmp/$N/current
poll 30 sh -c ". $L; [ -n \"\$(field $P cpu 'd.dashboard.id')\" ] && [ \"\$(field $P cpu 'd.dashboard.id')\" != \"$IDC\" ]"
sleep 3
echo "  the link switched to rel2, which holds the same files; no restart; after the next scans:"; both
echo "    the same ids as before the switch: $(same) ; versions of cpu: $(versions cpu)"

echo "== E7. the provider removed from the configuration"
rm /tmp/$N/provisioning/dashboards/team.yaml; restart
echo "  after the restart: cpu: $(api $P GET /api/dashboards/uid/cpu) ; search: $(list $P)"

echo "== E8. put back for the next questions (provider team, folder Team, the files in /tmp/ga/dashboards)"
rm -rf /tmp/$N/moved /tmp/$N/rel1 /tmp/$N/rel2 /tmp/$N/current; provider team Team; restart
echo "  search: $(list $P)"; both
