#!/bin/bash
# B2: the notifications of b1.sh on the versioned bucket of a1.sh to a3.sh: which event each kind of overwrite
# and delete sends. Works on the server in /tmp/mv (port 9101); the receiver listens on port 9211.
. "$(dirname "$0")/lib.sh"
W=/tmp/mv; use $W 9101
ARN=arn:minio:sqs::indexer:webhook
ver() { $MC ls --versions --json "m/reports/$1" | python3 -c 'import json, sys; print([json.loads(l)["versionId"] for l in sys.stdin][int(sys.argv[1]) - 1])' $2; }
pkill -f "hook.py 9211" 2>/dev/null
{
echo "april, first" > $W/apr1.txt; echo "april, second" > $W/apr2.txt
echo "== E1. a target and a rule on the server of the first questions"
hook 9211
m admin config set m notify_webhook:indexer endpoint=http://127.0.0.1:9211/hook | head -1 | sed 's/^/  /'
echo "  restart: $(restart)"
echo "  targets: $(arns)"
echo "  mc event add m/reports $ARN --event put,delete: $(m event add m/reports $ARN --event put,delete)"
echo "  the versioning of the bucket: $(m version info m/reports)"

echo "== E2. writes"
m cp $W/apr1.txt m/reports/april.txt > /dev/null; echo "  a first write of april.txt:"; got
m cp $W/apr2.txt m/reports/april.txt > /dev/null; echo "  an overwrite:"; got
vs m/reports/april.txt

echo "== E3. a delete without a version"
echo "  $(m rm m/reports/april.txt)"; got
echo "== E4. the same delete again (the object is already deleted)"
s3 DELETE /reports/april.txt; got
echo "  versions:"; vs m/reports/april.txt

echo "== E5. the delete marker is removed: the object is back"
DM=$(ver april.txt 1)
echo "  $(m rm --version-id $DM m/reports/april.txt)"; got
echo "  mc cat april.txt: $(m cat m/reports/april.txt)"
m rm m/reports/april.txt > /dev/null; got > /dev/null
echo "  deleted once more, and the new marker removed with a single DELETE request that names its version id:"; s3 DELETE "/reports/april.txt?versionId=$(ver april.txt 1)"; got
echo "  mc cat april.txt: $(m cat m/reports/april.txt)"

echo "== E6. one old version is removed by its id: the object stays as it is"
echo "  $(m rm --version-id $(ver april.txt 2) m/reports/april.txt)"; got
echo "  mc cat april.txt: $(m cat m/reports/april.txt)"

echo "== E7. the only version left is removed by its id: the object is gone for good"
echo "  $(m rm --version-id $(ver april.txt 1) m/reports/april.txt)"; got
echo "  versions of april.txt: $(vs m/reports/april.txt | wc -l)"

echo "== E8. a delete of an object that never was there"
s3 DELETE /reports/never.txt; got

echo "== E9. an object under the excluded prefix tmp/"
m cp $W/apr1.txt m/reports/tmp/x.txt > /dev/null; echo "  a write:"; got
echo "  $(m rm m/reports/tmp/x.txt)"; got

echo "== E10b. the first question's export brought back once more by copying its old version"
EV=$($MC ls --versions --json m/reports/export.csv | python3 -c 'import json,sys; print([d["versionId"] for d in map(json.loads, sys.stdin) if d["etag"].endswith("-2")][-1])')
m cp $W/apr1.txt m/reports/export.csv > /dev/null; got > /dev/null
m cp --version-id $EV m/reports/export.csv m/reports/export.csv > /dev/null; echo "  mc cp --version-id <the version the first question wrote> m/reports/export.csv m/reports/export.csv:"; got 3
python3 -c 'import json; d = json.load(open("/tmp/mv/hook.log.last.json")); r = d["Records"][0]; print("    its record: eventName %s, eTag %s, size %s" % (r["eventName"], r["s3"]["object"]["eTag"], r["s3"]["object"]["size"]))'

echo "== E10. while versioning is suspended"
m cp $W/apr1.txt m/reports/may.txt > /dev/null; got > /dev/null
m version suspend m/reports
m cp $W/apr2.txt m/reports/may.txt > /dev/null; echo "  an overwrite of may.txt:"; got
m cp $W/apr1.txt m/reports/may.txt > /dev/null; echo "  a second overwrite (the text of the first is lost):"; got
echo "  $(m rm m/reports/may.txt)"; got
echo "  versions:"; vs m/reports/may.txt
m version enable --excluded-prefixes "tmp/*" m/reports > /dev/null

} 2>&1 | ids
