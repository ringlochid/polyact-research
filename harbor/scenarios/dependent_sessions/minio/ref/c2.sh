#!/bin/bash
# C2: the same settings given as environment variables, against the values stored with mc admin config set.
# Goes on with the server of c1.sh (/tmp/ms, port 9103): stored are cors_allow_origin=https://portal.lab.example,
# site region=env-lab-1 and the webhook target audit.
. "$(dirname "$0")/lib.sh"
W=/tmp/ms; use $W 9103
cors() { curl -s -i -m 5 -X OPTIONS -H "Origin: $1" -H "Access-Control-Request-Method: GET" "http://127.0.0.1:9103/first/a.txt" | tr -d '\r' | grep -i "^access-control-allow-origin" || echo "(no Access-Control-Allow-Origin header)"; }
# region : the region the server is in, read from the location of a bucket (asked with a signature the server accepts for that call)
region() { echo "$(curl -s -m 5 --aws-sigv4 "aws:amz:us-east-1:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD "http://127.0.0.1:9103/first?location" | grep -o '<LocationConstraint[^>]*>[^<]*' | sed -E 's/<[^>]*>//')" | sed 's/^$/(none)/'; }
again() { mstop $W; mstart $W 9103 "$@"; }
pkill -f "hook.py 9221" 2>/dev/null; pkill -f "hook.py 9222" 2>/dev/null; mkdir -p $W/r2; D=$W/r2; hook 9222; D=$W; hook 9221
{
echo "== E1. cors_allow_origin: the variable against the stored value"
again MINIO_API_CORS_ALLOW_ORIGIN=http://app.lab.example
echo "  started with MINIO_API_CORS_ALLOW_ORIGIN=http://app.lab.example ; stored is https://portal.lab.example"
echo "    preflight from http://app.lab.example: $(cors http://app.lab.example)"
echo "    preflight from https://portal.lab.example: $(cors https://portal.lab.example)"
echo "    mc admin config get m api:"; m admin config get m api | cut -c1-110 | sed 's/^/      /'
echo "  mc admin config set m api cors_allow_origin=https://third.lab.example, the variable still set:"; m admin config set m api cors_allow_origin=https://third.lab.example | sed 's/^/    /'
echo "    preflight from https://third.lab.example: $(cors https://third.lab.example)"
echo "    preflight from http://app.lab.example: $(cors http://app.lab.example)"
echo "    mc admin config get m api:"; m admin config get m api | cut -c1-110 | sed 's/^/      /'
again
echo "  started without the variable:"
echo "    preflight from http://app.lab.example: $(cors http://app.lab.example)"
echo "    preflight from https://third.lab.example: $(cors https://third.lab.example)"

echo "== E2. the region: the variable against the stored value"
echo "  stored: $(m admin config get m site) ; the server's region: $(region)"
again MINIO_SITE_REGION=env-lab-2
echo "  started with MINIO_SITE_REGION=env-lab-2: the server's region: $(region)"
echo "    mc admin config get m site:"; m admin config get m site | sed 's/^/      /'
echo "    lines of the server log that name the region or the variable: $(grep -c -i 'region\|MINIO_SITE' $W/server.log)"
again MINIO_SITE_REGION=eu-lab-2
echo "  started with MINIO_SITE_REGION=eu-lab-2: the server's region: $(region)"
echo "    mc admin config get m site:"; m admin config get m site | sed 's/^/      /'
echo "    mc admin config set m site region=other-lab-3, the variable still set: $(m admin config set m site region=other-lab-3 | head -1) ; restart: $(restart)"
echo "    the server's region: $(region)"
again
echo "  started without the variable: the server's region: $(region)"
echo "  more values of the variable, each with a start of its own (stored is other-lab-3):"
for v in env-lab-2 envlab2 ENV-LAB-2 lab-env-2 e-lab-2; do again MINIO_SITE_REGION=$v; echo "    MINIO_SITE_REGION=$v: the server's region: $(region)"; done
m admin config set m site region=env-lab-1 > /dev/null; again
echo "  stored again as env-lab-1 (mc admin config set), no variable: the server's region: $(region)"

echo "== E3. a webhook target given by variables"
again MINIO_NOTIFY_WEBHOOK_ENABLE_PAGER=on MINIO_NOTIFY_WEBHOOK_ENDPOINT_PAGER=http://127.0.0.1:9221/hook
echo "  started with MINIO_NOTIFY_WEBHOOK_ENABLE_PAGER=on and MINIO_NOTIFY_WEBHOOK_ENDPOINT_PAGER=http://127.0.0.1:9221/hook"
echo "    targets: $(arns)"
echo "    mc admin config get m notify_webhook:PAGER:"; m admin config get m notify_webhook:PAGER | sed 's/^/      /'
echo "    mc admin config get m notify_webhook:pager: $(m admin config get m notify_webhook:pager)"
echo "  mc admin config set m notify_webhook:pager endpoint=http://127.0.0.1:9221/other, the variables still set:"; m admin config set m notify_webhook:pager endpoint=http://127.0.0.1:9221/other | sed 's/^/    /'
echo "    restart: $(restart)"
echo "    targets: $(arns)"
echo "  the same name in capitals, stored with the address of another receiver: mc admin config set m notify_webhook:PAGER endpoint=http://127.0.0.1:9222/hook"
m admin config set m notify_webhook:PAGER endpoint=http://127.0.0.1:9222/hook | sed 's/^/    /'
echo "    restart: $(restart)"
echo "    targets: $(arns)"
m event add m/first arn:minio:sqs:env-lab-1:PAGER:webhook --event put > /dev/null
: > $W/hook.log; : > $W/r2/hook.log; m cp $W/a.txt m/first/p1.txt > /dev/null; sleep 2
echo "    an upload under a rule that names PAGER: the receiver of the variables got $(grep -c . $W/hook.log) event(s), the receiver of the stored target got $(grep -c . $W/r2/hook.log)"
again
echo "  started without the variables: targets: $(arns)"
: > $W/hook.log; : > $W/r2/hook.log; m cp $W/a.txt m/first/p2.txt > /dev/null; sleep 2
echo "    the same upload: the receiver of the variables got $(grep -c . $W/hook.log) event(s), the receiver of the stored target got $(grep -c . $W/r2/hook.log)"
m event rm m/first --force > /dev/null

echo "== E4. what is left for the next question"
echo "  stored: $(m admin config get m site) ; $(m admin config get m api | grep -o 'cors_allow_origin=[^ ]*') ; targets $(arns)"
} 2>&1 | ids
