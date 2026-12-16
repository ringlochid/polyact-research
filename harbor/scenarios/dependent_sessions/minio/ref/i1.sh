#!/bin/bash
# I1: object names: which the server refuses, and what happens when an object and a "folder" have the same name.
# Directory /tmp/mi, API port 9104.
. "$(dirname "$0")/lib.sh"
mcbuild
W=/tmp/mi; mstop $W; rm -rf $W; mkdir -p $W; mstart $W 9104
# put <name> [label] : upload one byte under the name as it is written, print the status and the error
put() { local out; out=$(curl -s -m 10 --aws-sigv4 "aws:amz:us-east-1:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD -X PUT --data-binary x --path-as-is -w ' [%{http_code}]' "http://127.0.0.1:9104/names/$1" | tr -d '\n' | sed -E 's/<\?xml[^>]*>//; s/<Key>.*<\/Key>//; s/<BucketName>.*<\/HostId>//; s/<Resource>.*<\/HostId>//; s/<\/?Error>//g; s/&#34;/"/g'); printf '  PUT %-34s %s\n' "${2:-$1}" "$out"; }
get() { echo "$(curl -s -o /dev/null -m 10 --aws-sigv4 "aws:amz:us-east-1:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD -w '%{http_code}' "http://127.0.0.1:9104/names/$1")"; }
keys() { curl -s -m 10 --aws-sigv4 "aws:amz:us-east-1:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD "http://127.0.0.1:9104/names?list-type=2$1" | grep -o '<Key>[^<]*</Key>\|<Prefix>[^<]\+</Prefix>\|<KeyCount>[0-9]*</KeyCount>' | sed -E 's/<\/[A-Za-z]*>//; s/<Key>/key /; s/<Prefix>/prefix /; s/<KeyCount>/count /' | tr '\n' ';'; echo; }
{
m mb m/names
echo "== E1. how long a name may be"
put "$(python3 -c 'print("L" * 255)')" "one part of 255 characters"
put "$(python3 -c 'print("M" * 256)')" "one part of 256 characters"
put "$(python3 -c 'import urllib.parse; print(urllib.parse.quote(chr(228) * 127))')" "one part of 127 characters a-umlaut (254 bytes)"
put "$(python3 -c 'import urllib.parse; print(urllib.parse.quote(chr(228) * 128))')" "one part of 128 characters a-umlaut (256 bytes)"
put "$(python3 -c 'print("d/" * 400 + "x")')" "400 short parts, 801 characters"
put "$(python3 -c 'print("/".join(["s" * 250] * 4) + "/" + "t" * 20)')" "five parts, 1024 characters"
put "$(python3 -c 'print("/".join(["u" * 250] * 4) + "/" + "t" * 21)')" "five parts, 1025 characters"

echo "== E2. shapes that are refused"
put "x//y"; put "p/./q"; put "p/../q"; put "./r"; put "end/."
echo "  and some that are taken:"
put "end."; put "sp%20ace" "sp ace (a space)"; put "b%5Cs" "b\\s (a backslash)"; put "q%3Fm" "q?m (a question mark)"

echo "== E3. an object and objects below its name"
put "a"; put "a/b"; put "a/b/c"
echo "  GET a: $(get a) ; GET a/b: $(get a/b) ; GET a/b/c: $(get a/b/c)"
echo "  ListObjectsV2 of the bucket: $(keys '' | sed -E 's/key [LM]{20,}/key L.../; s/key d\/[d\/]*x/key d\/...\/x/; s/key s{20,}[st\/]*/key s...\/t.../')"
echo "  ListObjectsV2 with prefix a/: $(keys '&prefix=a/')"
echo "  ListObjectsV2 with prefix a and delimiter /: $(keys '&prefix=a&delimiter=/')"
echo "  mc ls -r m/names/a: $(m ls -r m/names/a | sed -E 's/^\[[^]]*\] *//' | tr '\n' ';')"
echo "  mc stat m/names/a/b: $(m stat m/names/a/b | head -1)"
echo "  mc cat m/names/a/b: $(m cat m/names/a/b)"
echo "  mc rm -r --force m/names/a/: $(m rm -r --force m/names/a/ | tr '\n' ';') ; afterwards GET a/b: $(get a/b)"
echo "  the other order, in a second place: first z/b, then z"
put "z/b"; put "z"
echo "  ListObjectsV2 with prefix z: $(keys '&prefix=z')"
echo "  mc rm m/names/a: $(m rm m/names/a)"
echo "  ListObjectsV2 with prefix a: $(keys '&prefix=a')"
echo "  mc rm m/names/a/b: $(m rm m/names/a/b)"
echo "  ListObjectsV2 with prefix a: $(keys '&prefix=a')"

echo "== E4. a name that ends in a slash"
put "dir/"; put "dir/inside"
echo "  ListObjectsV2 with prefix dir: $(keys '&prefix=dir')"
echo "  GET dir/: $(get dir/) ; mc ls m/names/dir/: $(m ls m/names/dir/ | sed -E 's/^\[[^]]*\] *//' | tr '\n' ';')"
echo "  on the drive, under the bucket: $(ls $W/data/names | grep -v '^[LMdsu]\{3,\}\|^d$\|^s' | tr '\n' ' ')"

echo "== E5. emptying the bucket"
echo "  mc rm -r --force m/names: $(m rm -r --force m/names | wc -l) object(s) removed"
echo "  mc ls -r m/names afterwards: $(m ls -r m/names | sed -E 's/^\[[^]]*\] *//' | tr '\n' ';')"
echo "  mc rb m/names: $(m rb m/names)"
echo "  still readable: GET z/b: $(get z/b)"
echo "  mc rm m/names/z/b: $(m rm m/names/z/b) ; mc rb m/names: $(m rb m/names)"
} 2>&1 | ids
