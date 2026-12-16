#!/bin/bash
# C1: settings stored with mc admin config set: when a change applies, what is shown before a restart, what is
# refused, and what setting the region changes for clients. Directory /tmp/ms, API port 9103, receiver on port
# 9221; the later scripts go on with this server.
. "$(dirname "$0")/lib.sh"
mcbuild
W=/tmp/ms; mstop $W; pkill -f "hook.py 9221" 2>/dev/null; rm -rf $W; mkdir -p $W; mstart $W 9103
cors() { curl -s -i -m 5 -X OPTIONS -H "Origin: $1" -H "Access-Control-Request-Method: GET" "http://127.0.0.1:9103/first/a.txt" | tr -d '\r' | grep -i "^access-control-allow-origin" || echo "(no Access-Control-Allow-Origin header)"; }
loc() { REGION=${1:-us-east-1} s3 GET "/first?location" | grep -o "<LocationConstraint>.*</LocationConstraint>\|<Code>[A-Za-z]*</Code>" | tr '\n' ' '; }
signed() { curl -s -m 5 --aws-sigv4 "aws:amz:$1:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD "http://127.0.0.1:9103/first/a.txt" | sed -E 's/<\?xml[^>]*>//; s/<Key>.*//; s/&#39;/'"'"'/g' | tr -d '\n' | cut -c1-200; echo; }
{
echo "the text of a.txt" > $W/a.txt; m mb m/first; m cp $W/a.txt m/first/a.txt > /dev/null
echo "== E1. a setting of the api group: cors_allow_origin"
echo "  stored: $(m admin config get m api | grep -o 'cors_allow_origin=[^ ]*')"
echo "  preflight from http://app.lab.example: $(cors http://app.lab.example)"
echo "  mc admin config set m api cors_allow_origin=https://portal.lab.example:"; m admin config set m api cors_allow_origin=https://portal.lab.example | sed 's/^/    /'
echo "  at once, no restart: preflight from http://app.lab.example: $(cors http://app.lab.example)"
echo "                       preflight from https://portal.lab.example: $(cors https://portal.lab.example)"

echo "== E2. the region"
echo "  location of the bucket: $(loc)"
LINK=$(m share download --expire 2h m/first/a.txt | sed -n "s/^Share: //p")
echo "  a presigned download link for a.txt, made now with mc share download (2 hours): it is signed for $(echo "$LINK" | grep -o "X-Amz-Credential=[^&]*" | sed -E "s/X-Amz-Credential=[^%]*%2F[0-9]+%2F//; s/%2Fs3.*//") ; fetched now: $(curl -s -m 5 "$LINK")"
echo "  mc admin config set m site region=env-lab-1:"; m admin config set m site region=env-lab-1 | sed 's/^/    /'
echo "  before a restart:"
echo "    mc admin config get m site: $(m admin config get m site)"
echo "    mc admin config export m, the line of site: $(m admin config export m | grep '^site')"
echo "    location of the bucket: $(loc)"
echo "    mc admin config history m has the entry: $(m admin config history m --count 10 | grep 'site region')"
echo "  restart: $(restart)"
echo "  after the restart:"
echo "    mc admin config get m site: $(m admin config get m site)"
echo "    location of the bucket: $(loc env-lab-1)"
echo "    the presigned link made before the change, fetched now: $(curl -s -m 5 "$LINK" | sed -E "s/<\?xml[^>]*>//; s/<RequestId>.*//" | tr -d '\n' | cut -c1-260)"
LINK2=$(m share download --expire 2h m/first/a.txt | sed -n "s/^Share: //p")
echo "    a link made after the restart: signed for $(echo "$LINK2" | grep -o "X-Amz-Credential=[^&]*" | sed -E "s/X-Amz-Credential=[^%]*%2F[0-9]+%2F//; s/%2Fs3.*//") ; fetched: $(curl -s -m 5 "$LINK2")"

echo "== E3. a webhook target"
D=$W; hook 9221
echo "  mc admin config set m notify_webhook:audit endpoint=http://127.0.0.1:9221/hook:"; m admin config set m notify_webhook:audit endpoint=http://127.0.0.1:9221/hook | sed 's/^/    /'
echo "  before a restart: targets: $(arns) ; config get: $(m admin config get m notify_webhook:audit)"
echo "  restart: $(restart)"
echo "  after the restart: targets: $(arns)"

echo "== E3b. the value on the server's drive"
# Searched byte by byte with Python: the files hold NUL bytes, at which the container's grep stops reading a line.
look() { python3 - "$1" "$2" <<'PY'
import os, sys
root, word = sys.argv[1], sys.argv[2].encode()
for d, _, fs in sorted(os.walk(root)):
    for f in sorted(fs):
        b = open(os.path.join(d, f), "rb").read(); i = b.find(word)
        if i >= 0:
            p = os.path.relpath(os.path.join(d, f), root)
            p = p if "/history/" not in "/" + p else "config/history/<id>.kv/xl.meta"
            j, k = i, i + len(word)
            while j > 0 and 32 <= b[j - 1] < 127 and i - j < 30: j -= 1
            while k < len(b) and 32 <= b[k] < 127 and k - i < len(word) + 4: k += 1
            print("    %s: %s" % (p, b[j:k].decode("ascii")))
PY
}
echo "  where env-lab-1 is in .minio.sys:"; look $W/data/.minio.sys env-lab-1 | sort -u
echo "  where app.lab.example is in .minio.sys:"; look $W/data/.minio.sys app.lab.example | sort -u
echo "  mc admin config history shows it: $(m admin config history m 2>&1 | grep -c env-lab-1) line(s) with env-lab-1"

echo "== E4. what is refused when it is set"
for kv in "api requests_max=many" "api nosuchkey=1" "nosuchgroup a=1" "scanner speed=warp" "site region=bad/region" "notify_webhook:x endpoint=not-a-url" "notify_webhook:y endpoint=http://127.0.0.1:9229/nobody-listens"; do
	echo "  mc admin config set m $kv"; m admin config set m $kv | sed 's/^/    /' | cut -c1-240
done

echo "== E5. what the region changes for clients"
echo "  mc ls m/first: $(m ls m/first | sed -E 's/^\[[^]]*\] *//')"
echo "  mc cat m/first/a.txt: $(m cat m/first/a.txt)"
echo "  a GET of the object signed for us-east-1: $(signed us-east-1)"
echo "  the same signed for env-lab-1: $(signed env-lab-1)"
echo "  an upload signed for us-east-1: $(curl -s -m 5 --aws-sigv4 "aws:amz:us-east-1:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD -X PUT --data-binary x "http://127.0.0.1:9103/first/b.txt" | grep -o '<Code>[A-Za-z]*</Code>')"
echo "  the location of the bucket asked with a signature for us-east-1: $(loc us-east-1)"

echo "== E6. what is left for the next questions"
echo "  the server runs on port 9103 with its data in $W/data; stored: $(m admin config get m site) ; $(m admin config get m api | grep -o 'cors_allow_origin=[^ ]*') ; targets $(arns)"
} 2>&1 | ids
