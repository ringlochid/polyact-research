#!/bin/bash
# B1: saving dashboards through the HTTP API: versions, overwriting, folders, restoring. An instance of its own, gb
# (port 3102); nothing of the provisioning questions is used.
. "$(dirname "$0")/lib.sh"
N=gb; P=3102
rm -rf /tmp/$N; gstart $N $P
D='"schemaVersion": 39, "panels": []'
save() { api $P POST /api/dashboards/db "$1"; }
ver() { api $P GET /api/dashboards/uid/$1/versions | js '(d.versions || d).map(v => v.version + " " + JSON.stringify(v.message)).join(" ; ")'; }
where() { api $P GET /api/dashboards/uid/$1 | js 'd.dashboard ? JSON.stringify({id: d.dashboard.id, uid: d.dashboard.uid, version: d.dashboard.version, tags: d.dashboard.tags, folder: d.meta.folderTitle}) : JSON.stringify(d)'; }

echo "== E1. saving the same dashboard again"
echo "  create (uid web): $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", $D}}")"
echo "  again, no version field: $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", \"tags\": [\"a\"], $D}}")"
echo "  again, version 1 (the current one): $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", \"tags\": [\"a\"], \"version\": 1, $D}, \"message\": \"tag a\"}")"
echo "  again, version 1 (now stale): $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", \"tags\": [\"b\"], \"version\": 1, $D}}")"
echo "  a version that is ahead (9): $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", \"tags\": [\"b\"], \"version\": 9, $D}}")"
echo "  the stale one with overwrite: true: $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", \"tags\": [\"b\"], \"version\": 1, $D}, \"overwrite\": true}")"
echo "  the same content once more, current version: $(save "{\"dashboard\": {\"uid\": \"web\", \"title\": \"Web\", \"tags\": [\"b\"], \"version\": 3, $D}}")"
echo "  now: $(where web) ; versions: $(ver web)"

echo "== E2. titles, uids and ids"
echo "  another uid, the same title: $(save "{\"dashboard\": {\"uid\": \"web2\", \"title\": \"Web\", $D}}")"
echo "  no uid, the same title: $(save "{\"dashboard\": {\"title\": \"Web\", $D}}" | sed -E 's/"uid":"[a-z0-9]+"/"uid":"(generated)"/; s#/d/[a-z0-9]+/#/d/(generated)/#')"
echo "  an id that does not exist: $(save "{\"dashboard\": {\"id\": 999, \"title\": \"Ghost\", $D}}")"
echo "  the id of web (1) with another uid, overwrite: $(save "{\"dashboard\": {\"id\": 1, \"uid\": \"web-new\", \"title\": \"Web\", $D}, \"overwrite\": true}")"
echo "    /api/dashboards/uid/web now: $(api $P GET /api/dashboards/uid/web) ; uid web-new: $(where web-new)"

echo "  addresses in the answer of a save, for some titles:"
for t in "Überblick – Köln/Ost" "Release train 2026-12 – checkout, payments & invoicing"; do echo "    $t -> $(save "{\"dashboard\": {\"title\": \"$t\", $D}}" | js 'd.url.replace(/\/d\/[a-z0-9]+\//, "/d/<uid>/") + " (slug " + d.slug + ")"')"; done

echo "== E3. folders"
echo "  folder: $(api $P POST /api/folders '{"uid": "ops", "title": "Ops"}' | js '"uid " + d.uid + " title " + d.title')"
echo "  create in the folder (folderUid ops): $(save "{\"dashboard\": {\"uid\": \"db\", \"title\": \"DB\", $D}, \"folderUid\": \"ops\"}")"
echo "    it is in: $(where db)"
echo "  save it again, the body without folderUid: $(save "{\"dashboard\": {\"uid\": \"db\", \"title\": \"DB\", \"tags\": [\"x\"], \"version\": 1, $D}}")"
echo "    it is in: $(where db)"
echo "  save it again with folderUid ops: $(save "{\"dashboard\": {\"uid\": \"db\", \"title\": \"DB\", \"tags\": [\"x\"], \"version\": 2, $D}, \"folderUid\": \"ops\"}")"
echo "    it is in: $(where db)"
echo "  a folderUid that does not exist: $(save "{\"dashboard\": {\"uid\": \"db\", \"title\": \"DB\", \"version\": 3, $D}, \"folderUid\": \"nowhere\"}")"

echo "== E4. versions and restoring"
echo "  versions of web-new: $(ver web-new)"
echo "  restore version 2: $(api $P POST /api/dashboards/uid/web-new/restore '{"version": 2}')"
echo "    now: $(where web-new) ; versions: $(ver web-new)"
echo "  restore a version that does not exist: $(api $P POST /api/dashboards/uid/web-new/restore '{"version": 77}')"

echo "== E5. deleting"
echo "  delete web-new: $(api $P DELETE /api/dashboards/uid/web-new)"
echo "  create a dashboard with the uid web-new again: $(save "{\"dashboard\": {\"uid\": \"web-new\", \"title\": \"Web\", $D}}")"
echo "    versions: $(ver web-new)"
echo "  delete the folder Ops, with db in it: $(api $P DELETE /api/folders/ops) ; db now: $(api $P GET /api/dashboards/uid/db)"
gstop $N
