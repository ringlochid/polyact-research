#!/bin/bash
# B1: bucket notifications to a webhook: setting the target up, what arrives, what happens while the receiver is
# away or answers with an error, with and without a queue directory. Directory /tmp/mn, API port 9102, receiver on
# port 9201.
. "$(dirname "$0")/lib.sh"
mcbuild
W=/tmp/mn; mstop $W; pkill -f "hook.py 9201" 2>/dev/null; rm -rf $W; mkdir -p $W; mstart $W 9102
ARN=arn:minio:sqs::indexer:webhook
slog() { grep -i "$1" $W/server.log | sed -E 's/^ +//' | sort -u | head -${2:-3} | cut -c1-230 | sed 's/^/    server log: /'; }
{
echo data > $W/f.txt
echo "== E1. setting the target up"
echo "  the receiver is not running: mc admin config set m notify_webhook:indexer endpoint=http://127.0.0.1:9201/hook auth_token=sesame"
m admin config set m notify_webhook:indexer endpoint=http://127.0.0.1:9201/hook auth_token=sesame | sed 's/^/    /'
hook 9201
echo "  the receiver is running: the same command"
m admin config set m notify_webhook:indexer endpoint=http://127.0.0.1:9201/hook auth_token=sesame | sed 's/^/    /'
m mb m/inbox
echo "  before a restart:"
echo "    targets the server has: $(arns)"
echo "    mc event add m/inbox $ARN --event put,delete: $(m event add m/inbox $ARN --event put,delete)"
echo "    mc admin config get m notify_webhook:indexer: $(m admin config get m notify_webhook:indexer)"
echo "  mc admin service restart m --json: $(restart)"
echo "  after the restart:"
echo "    targets the server has: $(arns)"
echo "    mc event add m/inbox $ARN --event put,delete: $(m event add m/inbox $ARN --event put,delete)"
echo "    mc event ls: $(m event ls m/inbox)"

echo "== E2. what arrives for an upload"
m cp $W/f.txt m/inbox/plain.txt > /dev/null; got
m cp $W/f.txt "m/inbox/my file (1).txt" > /dev/null; got
m cp $W/f.txt "m/inbox/2024/q1/übersicht.txt" > /dev/null; got
echo "  the body of the last one:"
python3 -c 'import json; d = json.load(open("/tmp/mn/hook.log.last.json")); r = d["Records"][0]; r["eventTime"] = "[time]"; r["responseElements"] = "..."; r["s3"]["object"]["sequencer"] = "..."; r["source"] = "..."; print(json.dumps(d, indent=1, ensure_ascii=False))' | sed 's/^/    /'

echo "== E2b. a big export uploaded with mc cp"
seq 1 3000000 > $W/export.csv
m cp $W/export.csv m/inbox/export.csv > /dev/null; got 3
python3 -c 'import json; d = json.load(open("/tmp/mn/hook.log.last.json")); print("    its record: eventName %s, eTag %s, size %s" % tuple(d["Records"][0][k] if k == "eventName" else d["Records"][0]["s3"]["object"][k] for k in ("eventName", "eTag", "size")))'

echo "== E3. which operations send an event under the rule for put and delete"
m cat m/inbox/plain.txt > /dev/null; m stat m/inbox/plain.txt > /dev/null; echo "  a read and a stat:"; got
m cp m/inbox/plain.txt m/inbox/copy.txt > /dev/null; echo "  a copy inside the bucket:"; got
m tag set m/inbox/plain.txt "state=seen" > /dev/null; echo "  setting a tag:"; got
m rm m/inbox/plain.txt > /dev/null; echo "  a delete:"; got
echo "  a delete of an object that is not there:"; s3 DELETE /inbox/not-there.txt; got

echo "== E4. the receiver is away, no queue directory"
unhook
t0=$(date +%s%N); echo "  upload away1.txt: $(m cp $W/f.txt m/inbox/away1.txt > /dev/null 2>&1; echo exit $?) ; it took under a second: $([ $(( ($(date +%s%N) - t0) / 1000000 )) -lt 1000 ] && echo yes || echo no)"
m cp $W/f.txt m/inbox/away2.txt > /dev/null; sleep 2
slog "targetID\|connection refused"
hook 9201; echo "  the receiver is back; 10 seconds later:"; got 10
m cp $W/f.txt m/inbox/back.txt > /dev/null; echo "  the next upload:"; got

echo "== E5. the receiver answers 500, no queue directory"
echo fail > $W/mode; m cp $W/f.txt m/inbox/fail1.txt > /dev/null; got 4
echo ok > $W/mode; echo "  it answers 200 again; 8 seconds later:"; got 8

echo "== E6. a slow receiver (it answers after 4 seconds)"
echo slow > $W/mode; t0=$(date +%s%N); m cp $W/f.txt m/inbox/slow1.txt > /dev/null; echo "  the upload took under a second: $([ $(( ($(date +%s%N) - t0) / 1000000 )) -lt 1000 ] && echo yes || echo no)"; got 5
echo ok > $W/mode

echo "== E7. with a queue directory and a queue limit of 5"
m admin config set m notify_webhook:indexer endpoint=http://127.0.0.1:9201/hook auth_token=sesame queue_dir=$W/queue queue_limit=5 | head -1 | sed 's/^/  /'
echo "  restart: $(restart)"
unhook
for i in 1 2 3 4 5 6 7; do m cp $W/f.txt m/inbox/q$i.txt > /dev/null; echo "  upload q$i.txt while the receiver is away: exit $?"; done
sleep 1; echo "  files under the queue directory: $(find $W/queue -type f | wc -l)"
slog "store limit" 1
hook 9201; echo "  the receiver is back; 15 seconds later:"; got 15 | sort
echo "  files under the queue directory: $(find $W/queue -type f | wc -l)"

echo "== E8. the receiver answers 500, with the queue directory"
echo fail > $W/mode; m cp $W/f.txt m/inbox/r1.txt > /dev/null; sleep 0.5; m cp $W/f.txt m/inbox/r2.txt > /dev/null; sleep 7
echo "  in 7 seconds the receiver got r1.txt $(grep -c 'key=r1.txt' $W/hook.log | sed -E 's/^(1)$/once/; s/^[0-9]+$/more than once/'), r2.txt $(grep -c 'key=r2.txt' $W/hook.log | sed -E 's/^0$/not at all/; s/^[0-9]+$/some times/') ; each answered 500"; : > $W/hook.log
echo ok > $W/mode; echo "  it answers 200 again; 12 seconds later:"; got 12
echo "  files under the queue directory: $(find $W/queue -type f | wc -l)"
} 2>&1 | ids
