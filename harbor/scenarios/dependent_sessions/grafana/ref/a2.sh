#!/bin/bash
# A2: two files that claim the same dashboard. Goes on with instance ga and the files A1 left in
# /tmp/ga/dashboards. Only the periodic scan is used here (updateIntervalSeconds: 10), no reload call: the script
# waits for the state it is after and prints it, without times. Two things depend on the moment the second file
# arrives (the duplicates are looked for every 30 seconds, the files are scanned every 10): which file's content
# the dashboard has while both are there, and whether the dashboard keeps its id when the copy is removed. The
# script prints neither; the answer explains both.
. "$(dirname "$0")/lib.sh"
N=ga; P=3101; DIR=/tmp/$N/dashboards; L="$(dirname "$0")/lib.sh"
lines() { echo $(( $(wc -l < /tmp/$N/grafana.log) )); }
since() { tail -n +$(( $1 + 1 )) /tmp/$N/grafana.log | grep -E 'provisioning.*level=(warn|error)' | grep -E "$2" | sed -E 's/ t=[0-9T:.Z+-]+//' | sort -u | cut -c1-240; }
logged() { poll $1 sh -c "tail -n +$(( $2 + 1 )) /tmp/$N/grafana.log | grep -q '$3'"; }
content() { api $P GET /api/dashboards/uid/$1 | js 'd.dashboard ? JSON.stringify({title: d.dashboard.title, panel: d.dashboard.panels[0].title, folder: d.meta.folderTitle, provisioned: d.meta.provisioned, file: d.meta.provisionedExternalId}) : JSON.stringify(d)'; }

echo "== E1. where this starts"
echo "  files: $(ls $DIR | tr '\n' ' ')"
echo "  cpu: $(shown $P cpu)"
echo "  mem: $(shown $P mem)"

echo "== E2. a second file with the uid of cpu"
MARK=$(lines)
dash cpu "CPU (copy)" "panel of the copy" > $DIR/cpu-copy.json
logged 50 $MARK 'the same UID is used more than once'
echo "  cpu-copy.json added (uid cpu, title \"CPU (copy)\", another panel). Some scans later:"
echo "    dashboards with the uid cpu: $(api $P GET '/api/search?query=CPU' | js 'd.filter(x => x.uid === "cpu").length')"
echo "    its content is that of one of the two files: $(api $P GET /api/dashboards/uid/cpu | js '["CPU|from an old copy|cpu-main.json", "CPU (copy)|panel of the copy|cpu-copy.json"].includes([d.dashboard.title, d.dashboard.panels[0].title, d.meta.provisionedExternalId].join("|")) ? "yes" : "no"')"
echo "  the log since the copy was added (warnings about provisioning, each once):"
since $MARK 'UID|duplicates' | sed 's/^/    /'

echo "== E3. the other files of the provider, while both files are there"
MARK=$(lines)
echo "  mem before: $(shown $P mem)"
dash mem "Memory" "edited while the duplicate is there" > $DIR/mem.json; dash disk "Disk" > $DIR/disk.json
logged 25 $MARK 'Not saving new dashboard.*disk.json'; sleep 1
echo "  mem.json edited and disk.json added. After a scan:"
echo "    mem: $(shown $P mem)"
echo "    disk: $(api $P GET /api/dashboards/uid/disk)"
echo "    log since, about these two files:"; since $MARK 'mem.json|disk.json' | sed 's/^/      /'

echo "== E4. the copy removed again"
rm $DIR/cpu-copy.json
poll 70 sh -c ". $L; [ -n \"\$(field $P disk 'd.dashboard.id')\" ] && [ -n \"\$(field $P cpu 'd.dashboard.id')\" ]"
echo "  cpu-copy.json removed. Some scans later:"
echo "    cpu: $(content cpu)"
echo "    mem: $(shown $P mem)"
echo "    disk: $(shown $P disk)"

echo "== E5. a copy saved with a byte order mark (the same uid as cpu)"
MARK=$(lines)
printf '\xef\xbb\xbf' > $DIR/cpu-bom.json; cat $DIR/cpu-main.json >> $DIR/cpu-bom.json
logged 25 $MARK 'cpu-bom.json'
echo "  cpu-bom.json: the bytes of cpu-main.json (the file of cpu) after EF BB BF. After a scan: cpu: $(content cpu)"
echo "  the log since:"; since $MARK 'cpu-bom|same UID|duplicates' | sed 's/^/    /'
dash bomcheck "BOM check" > $DIR/bomcheck.json; poll 70 sh -c ". $L; [ -n \"\$(field $P bomcheck 'd.dashboard.id')\" ]" && echo "  a new file added while cpu-bom.json is there gets its dashboard: $(shown $P bomcheck)" || echo "  a new file added while cpu-bom.json is there: no dashboard after 70 s"
echo "  warnings about duplicates since cpu-bom.json arrived: $(tail -n +$(( MARK + 1 )) /tmp/$N/grafana.log | grep -c -E 'same UID|duplicates')"
rm $DIR/cpu-bom.json $DIR/bomcheck.json; poll 25 sh -c ". $L; [ -z \"\$(field $P bomcheck 'd.dashboard.id')\" ]"

echo "== E6. two files with the same title, different uids"
MARK=$(lines)
dash mem2 "Memory" > $DIR/mem2.json
logged 50 $MARK 'dashboard title is not unique in folder'
echo "  mem2.json added (uid mem2, title Memory, like mem.json). Some scans later: search: $(list $P)"
echo "  the log since:"; since $MARK 'title|duplicates' | sed 's/^/    /'
rm $DIR/mem2.json $DIR/disk.json
poll 25 sh -c ". $L; [ -z \"\$(field $P mem2 'd.dashboard.id')\" ] && [ -z \"\$(field $P disk 'd.dashboard.id')\" ]"
echo "  mem2.json and disk.json removed. After a scan: search: $(list $P)"
# Wait until the provider writes again, so that the next question starts from a provider that works.
dash marker "Marker" > $DIR/marker.json; poll 70 sh -c ". $L; [ -n \"\$(field $P marker 'd.dashboard.id')\" ]"
rm $DIR/marker.json; poll 25 sh -c ". $L; [ -z \"\$(field $P marker 'd.dashboard.id')\" ]"

echo "  a copy with a uid and a title of its own: cpu-copy.json (uid cpu-copy, title \"CPU main – copy for the eu-west-1 migration (do not use)\")"
dash cpu-copy "CPU main – copy for the eu-west-1 migration (do not use)" > $DIR/cpu-copy.json; poll 40 sh -c ". $L; [ -n \"\$(field $P cpu-copy 'd.dashboard.id')\" ]"
echo "    the search: $(api $P GET '/api/search?query=copy' | js 'd.map(x => JSON.stringify(x.title) + " => " + x.url).join(" | ")') ; meta.url: $(field $P cpu-copy 'd.meta.url')"
rm $DIR/cpu-copy.json; poll 25 sh -c ". $L; [ -z \"\$(field $P cpu-copy 'd.dashboard.id')\" ]"
echo "    removed again"

echo "== E7. what is left for the next question"
echo "  files: $(ls $DIR | tr '\n' ' ')"
echo "  search: $(list $P)"
echo "  cpu: $(content cpu)"
echo "  mem: $(shown $P mem)"
