#!/bin/bash
# A1: what overwrites and deletes do in a bucket where versioning was turned on after the first objects were
# written. Directory /tmp/mv, API port 9101; the later scripts go on with this server and the bucket reports.
. "$(dirname "$0")/lib.sh"
mcbuild
W=/tmp/mv; mstop $W; rm -rf $W; mkdir -p $W; mstart $W 9101
# ver <object> <which> : the id of a version of the object; <which> is its place in the listing, newest first
ver() { $MC ls --versions --json "m/reports/$1" | python3 -c 'import json, sys; print([json.loads(l)["versionId"] for l in sys.stdin][int(sys.argv[1]) - 1])' $2; }
{
echo "january, first text" > $W/jan1.txt; echo "january, second text" > $W/jan2.txt; echo "january, third text" > $W/jan3.txt

echo "== E1. an object from before versioning, then versioning is enabled and it is overwritten"
m mb m/reports
m cp $W/jan1.txt m/reports/january.txt
m version info m/reports
m version enable m/reports
m cp $W/jan2.txt m/reports/january.txt
m cp $W/jan3.txt m/reports/january.txt
echo "  mc ls --versions:"; vs m/reports
echo "  the version null: $(m cat --version-id null m/reports/january.txt)"
echo "  the latest: $(m cat m/reports/january.txt)"

echo "== E2. a delete without a version"
echo "  mc rm: $(m rm m/reports/january.txt)"
echo "  mc ls: $(m ls m/reports | wc -l) line(s)"
echo "  mc ls --versions:"; vs m/reports
echo "  mc stat: $(m stat m/reports/january.txt | head -1)"
echo "  GET /reports/january.txt:"; s3 GET /reports/january.txt
echo "  HEAD /reports/january.txt:"; s3 HEAD /reports/january.txt
DM=$(ver january.txt 1)
echo "  GET of the delete marker by its version id:"; s3 GET "/reports/january.txt?versionId=$DM"
echo "  GET of the version below it by its id: $(m cat --version-id $(ver january.txt 2) m/reports/january.txt)"

echo "== E3. a delete of an object that is already deleted"
echo "  DELETE /reports/january.txt:"; s3 DELETE /reports/january.txt
echo "  mc rm: $(m rm m/reports/january.txt)"
echo "  mc rm --force: $(m rm --force m/reports/january.txt)"
echo "  mc ls --versions:"; vs m/reports
echo "  delete markers of the object: $(vs m/reports | grep -c ' DEL ')"

echo "== E4. a delete of an object that never was there"
echo "  DELETE /reports/never.txt:"; s3 DELETE /reports/never.txt
echo "  mc rm: $(m rm m/reports/never.txt)"
echo "  mc ls --versions (never.txt would be listed here): $(vs m/reports | grep -c never) line(s) for never.txt"

echo "== E5. bringing the object back"
echo "  remove the delete marker by its version id: $(m rm --version-id $DM m/reports/january.txt)"
echo "  mc ls: $(m ls m/reports | sed -E 's/^\[[^]]*\] *//')"
echo "  mc cat: $(m cat m/reports/january.txt)"
echo "  mc ls --versions:"; vs m/reports
echo "  the other way, with the marker in place: delete again, then copy an old version onto the name"
m rm m/reports/january.txt > /dev/null
m cp --version-id $(ver january.txt 3) m/reports/january.txt m/reports/january.txt > /dev/null; echo "    mc cp --version-id <the id of the second text> m/reports/january.txt m/reports/january.txt"
echo "    mc cat: $(m cat m/reports/january.txt)"
echo "    mc ls --versions:"; vs m/reports | sed 's/^/  /'

echo "== E5b. the monthly export: ETags"
seq 1 3000000 > $W/export.csv; echo "  export.csv: $(stat -c %s $W/export.csv) bytes, md5sum $(md5sum < $W/export.csv | cut -d' ' -f1)"
m cp $W/export.csv m/reports/export.csv > /dev/null; echo "  mc cp export.csv: ETag $(m stat --json m/reports/export.csv | python3 -c 'import json,sys; print(json.load(sys.stdin)["etag"])')"
m cp $W/jan1.txt m/reports/export.csv > /dev/null; echo "  overwritten by a small file: ETag $(m stat --json m/reports/export.csv | python3 -c 'import json,sys; print(json.load(sys.stdin)["etag"])')"
m cp --version-id $(ver export.csv 2) m/reports/export.csv m/reports/export.csv > /dev/null; echo "  mc cp --version-id <the export's first version> m/reports/export.csv m/reports/export.csv"
echo "  its versions now (newest first): $($MC ls --versions --json m/reports/export.csv | python3 -c 'import json,sys; print(" ; ".join("%s %s" % (d["etag"], d["size"]) for d in map(json.loads, sys.stdin)))')"
echo "  mc stat: ETag $(m stat --json m/reports/export.csv | python3 -c 'import json,sys; print(json.load(sys.stdin)["etag"])')"
echo "  the same version copied to another name: ETag $(m cp --version-id $(ver export.csv 3) m/reports/export.csv m/reports/export-copy.csv > /dev/null; m stat --json m/reports/export-copy.csv | python3 -c 'import json,sys; print(json.load(sys.stdin)["etag"])')"
m rm --versions --force m/reports/export-copy.csv > /dev/null

echo "== E6. deleting one version by its id"
OLD=$(ver january.txt 4)
echo "  mc rm --version-id <the second text>: $(m rm --version-id $OLD m/reports/january.txt)"
echo "  reading it afterwards:"; s3 GET "/reports/january.txt?versionId=$OLD"
echo "  mc ls --versions:"; vs m/reports

echo "== E7. what is left for the next questions"
m cp $W/jan1.txt m/reports/february.txt > /dev/null
echo "  the server runs on port 9101 with its data in $W/data; bucket reports:"; vs m/reports
} 2>&1 | ids
