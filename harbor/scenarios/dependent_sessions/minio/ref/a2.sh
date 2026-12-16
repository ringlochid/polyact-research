#!/bin/bash
# A2: versioning suspended for a while, and a prefix excluded from versioning. Goes on with the server and the
# bucket of a1.sh (/tmp/mv, port 9101).
. "$(dirname "$0")/lib.sh"
W=/tmp/mv; use $W 9101
{
echo "written while suspended, first" > $W/s1.txt; echo "written while suspended, second" > $W/s2.txt; echo "march, enabled" > $W/mar.txt
echo "== E1. the bucket before the suspension"
m cp $W/jan1.txt m/reports/old-style.txt > /dev/null   # stands for an object with only real version ids
m cp $W/mar.txt m/reports/march.txt > /dev/null
vs m/reports
echo "  january.txt has a version null (from before versioning) and versions with ids; february.txt and march.txt have only versions with ids"

echo "== E2. suspended: an overwrite"
m version suspend m/reports
m version info m/reports
echo "  january.txt, version null before: $(m cat --version-id null m/reports/january.txt)"
m cp $W/s1.txt m/reports/january.txt > /dev/null
echo "  after the overwrite, version null: $(m cat --version-id null m/reports/january.txt)"
echo "  mc ls --versions january.txt:"; vs m/reports/january.txt
m cp $W/s1.txt m/reports/march.txt > /dev/null
echo "  march.txt (only ids before) after an overwrite:"; vs m/reports/march.txt
m cp $W/s2.txt m/reports/march.txt > /dev/null
echo "  march.txt after a second overwrite:"; vs m/reports/march.txt
echo "  its version null now: $(m cat --version-id null m/reports/march.txt) ; the text of the first overwrite is in no version any more"

echo "== E3. suspended: a delete"
echo "  mc rm march.txt: $(m rm m/reports/march.txt)"
echo "  mc ls --versions march.txt:"; vs m/reports/march.txt
echo "  GET of version null:"; s3 GET "/reports/march.txt?versionId=null"
echo "  mc rm february.txt (only ids): $(m rm m/reports/february.txt)"
echo "  mc ls --versions february.txt:"; vs m/reports/february.txt
echo "  the version with an id can still be read: $(m cat --version-id $($MC ls --versions --json m/reports/february.txt | python3 -c 'import json, sys; print([json.loads(l)["versionId"] for l in sys.stdin][1])') m/reports/february.txt)"

echo "== E3b. on the drive: what a suspended overwrite does to the earlier content"
seq 1 100000 > $W/hundred.csv; echo "small text" > $W/small.txt
m cp $W/small.txt m/reports/drive-small.txt > /dev/null; m cp $W/hundred.csv m/reports/drive-big.csv > /dev/null
echo "  while versioning is suspended, drive-small.txt (11 bytes) and drive-big.csv (588,895 bytes) are written: each gets a version null with data"
for o in drive-small.txt drive-big.csv; do echo "  $o on the drive: $(find $W/data/reports/$o -type f -printf '%s %P\n' | sed -E 's/[0-9a-f-]{36}/<data dir>/g' | sort | tr '\n' ';' | sed 's/;/ ; /g')"; done
echo "x" > $W/x.txt; m cp $W/x.txt m/reports/drive-small.txt > /dev/null; m cp $W/x.txt m/reports/drive-big.csv > /dev/null
echo "  both overwritten, still suspended:"
for o in drive-small.txt drive-big.csv; do echo "  $o on the drive: $(find $W/data/reports/$o -type f -printf '%s %P\n' | sed -E 's/[0-9a-f-]{36}/<data dir>/g' | sort | tr '\n' ';' | sed 's/;/ ; /g')"; done
echo "  in MinIO's trash (.minio.sys/tmp/.trash), searched byte by byte for the earlier contents:"
python3 - $W/data/.minio.sys/tmp/.trash <<'PY'
import os, sys
root = sys.argv[1]; hits = []
for d, _, fs in os.walk(root):
    for f in fs:
        b = open(os.path.join(d, f), "rb").read()
        for label, word in (("drive-small.txt's 'small text'", b"small text"), ("drive-big.csv's '99999'", b"\n99999\n")):
            if word in b:
                hits.append("    %s in a file %s (%d bytes)" % (label, "xl.meta.bkp" if f == "xl.meta.bkp" else "<id>/" + f, len(b)))
print("\n".join(sorted(hits)) or "    nothing")
PY
m rm --versions --force m/reports/drive-small.txt > /dev/null; m rm --versions --force m/reports/drive-big.csv > /dev/null

echo "== E4. enabled again"
m version enable m/reports
m cp $W/mar.txt m/reports/march.txt > /dev/null
echo "  march.txt after a write:"; vs m/reports/march.txt
echo "  mc cat march.txt: $(m cat m/reports/march.txt)"

echo "== E5. turning versioning off altogether"
echo "  PUT ?versioning with Status Disabled:"; s3 PUT "/reports?versioning" -d '<VersioningConfiguration><Status>Disabled</Status></VersioningConfiguration>'
m version info m/reports

echo "== E6. a prefix excluded from versioning"
m version enable --excluded-prefixes "tmp/*" m/reports
m version info m/reports --json | python3 -c 'import json, sys; d = json.load(sys.stdin); print("  ", {k: v for k, v in d.get("versioning", d).items() if k != "MFADelete"})'
m cp $W/s1.txt m/reports/tmp/scratch.txt > /dev/null; m cp $W/s2.txt m/reports/tmp/scratch.txt > /dev/null
m cp $W/s1.txt m/reports/kept/scratch.txt > /dev/null; m cp $W/s2.txt m/reports/kept/scratch.txt > /dev/null
echo "  two writes to tmp/scratch.txt and two to kept/scratch.txt:"; vs -r m/reports | grep scratch
echo "  mc rm tmp/scratch.txt: $(m rm m/reports/tmp/scratch.txt)"
echo "  mc rm kept/scratch.txt: $(m rm m/reports/kept/scratch.txt)"
echo "  afterwards:"; vs -r m/reports | grep scratch
echo "  versions of tmp/scratch.txt left: $(vs -r m/reports | grep -c 'tmp/scratch')"

echo "== E7. what is left for the next question"
vs -r m/reports
} 2>&1 | ids
