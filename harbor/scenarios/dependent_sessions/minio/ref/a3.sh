#!/bin/bash
# A3: getting space back from a versioned bucket, and removing it. Goes on with the server of a1.sh (/tmp/mv,
# port 9101) and makes a bucket of its own, archive, for the removals; reports is left as it is.
. "$(dirname "$0")/lib.sh"
W=/tmp/mv; use $W 9101
used() { echo "  space: the bucket's directory on disk $(du -sk $W/data/archive | cut -f1) kB ; MinIO's trash on the same drive (.minio.sys/tmp/.trash) $(du -sk $W/data/.minio.sys/tmp/.trash 2>/dev/null | cut -f1) kB ; mc du: $(m du m/archive | awk '{print $1, $2, $3}') ; mc du --versions: $(m du --versions m/archive | awk '{print $1, $2, $3}')"; }
{
python3 -c 'import sys; [open("/tmp/mv/big%d" % i, "wb").write(bytes([65 + i]) * 300000) for i in (1, 2, 3)]'
echo "== E1. the load: a versioned bucket with objects of 300 kB"
m mb m/archive; m version enable m/archive
for f in big1 big2 big3; do m cp $W/$f m/archive/logs/app.log > /dev/null; done
m cp $W/big1 m/archive/logs/other.log > /dev/null
for f in big1 big2 big3; do m cp $W/$f m/archive/logs/live.log > /dev/null; done
m cp $W/big1 m/archive/keep.bin > /dev/null
vs -r m/archive; used
echo "  the files of logs/app.log (three versions) on the drive: $(find $W/data/archive/logs/app.log -type f -printf '%s %P\n' | sed -E 's/[0-9a-f-]{36}/<data dir>/g' | sort | tr '\n' ';' | sed 's/;/ ; /g')"
m cp $W/big1 m/archive/logs/sizes.log > /dev/null; s1=$(stat -c %s $W/data/archive/logs/sizes.log/xl.meta)
m cp $W/big2 m/archive/logs/sizes.log > /dev/null; s2=$(stat -c %s $W/data/archive/logs/sizes.log/xl.meta)
m cp $W/big3 m/archive/logs/sizes.log > /dev/null; s3=$(stat -c %s $W/data/archive/logs/sizes.log/xl.meta)
m rm m/archive/logs/sizes.log > /dev/null; s4=$(stat -c %s $W/data/archive/logs/sizes.log/xl.meta)
echo "  xl.meta of a new object logs/sizes.log: one version $s1 bytes, two $s2, three $s3, three and a delete marker $s4"
m rm --versions --force m/archive/logs/sizes.log > /dev/null

echo "== E2. mc rm --recursive --force of two objects of the prefix"
m rm --force m/archive/logs/app.log; m rm --force m/archive/logs/other.log
echo "  mc ls -r: $(m ls -r m/archive | sed -E 's/^\[[^]]*\] *//' | tr '\n' ';')"
vs -r m/archive; used
echo "  the same once more: $(m rm -r --force m/archive/logs/app.log | head -1) ; delete markers now: $(vs -r m/archive | grep -c ' DEL ')"

echo "== E3. mc rm --recursive --force --versions --non-current of the prefix"
m rm -r --force --versions --non-current m/archive/logs
echo "  left:"; vs -r m/archive; used

echo "== E4. mc rm --recursive --force --versions of the prefix"
m rm -r --force --versions m/archive/logs
echo "  left:"; vs -r m/archive; used

echo "== E5. removing the bucket"
m rm m/archive/keep.bin
echo "  mc ls: $(m ls m/archive | wc -l) line(s) ; ListObjectsV2: $(s3 GET '/archive?list-type=2' | grep -o '<KeyCount>[0-9]*</KeyCount>')"
echo "  mc rb: $(m rb m/archive)"
echo "  DELETE /archive:"; s3 DELETE /archive
echo "  what is in it: "; vs -r m/archive; used
echo "  mc rb --force: $(m rb --force m/archive)"
echo "  buckets: $(m ls m | sed -E 's/^\[[^]]*\] *//' | tr '\n' ' ')"
} 2>&1 | ids
