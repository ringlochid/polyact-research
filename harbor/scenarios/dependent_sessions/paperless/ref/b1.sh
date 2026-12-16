#!/bin/bash
# Reference for B1: the pre-consume script that converts the old accounting program's reports to UTF-8. Its own
# instance, "script" (the office's configuration plus PAPERLESS_PRE_CONSUME_SCRIPT), kept for B2. About a minute.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/b1.txt") 2>&1
redis_on
use script 3
fresh
office corrected
strip() { sed 's/^\[[^]]*\] //'; }
cp "$SRC/lab/to-utf8.sh" "$I/to-utf8.sh"; chmod +x "$I/to-utf8.sh"
export PAPERLESS_PRE_CONSUME_SCRIPT=$I/to-utf8.sh
md5() { md5sum < "$1" | cut -c1-8; }

section "B1.E0 the script"
sed 's/^/    /' "$I/to-utf8.sh"
worker_start 4; consumer_start 4

section "B1.E1 a report of the old accounting program (Windows-1252) goes through the script"
python3 "$SRC/lab/samples.py" "$I/work" reminder
cp "$I/work/Mahnung.txt" "$C/Mahnung.txt"; echo "$(now) Mahnung.txt saved into the share; md5 of these bytes: $(md5 "$I/work/Mahnung.txt")"
taken Mahnung.txt 20; quiet 10; show
grep -a -h -E "Executing pre-consume script|Consuming Mahnung" "$LOG" | strip | cut -c1-120
stored=$(ls "$I/media/documents/originals/"* | head -1)
echo "the file paperless keeps as the original: md5 $(md5 "$stored"); it is valid UTF-8: $(iconv -f UTF-8 -t UTF-8 "$stored" > /dev/null 2>&1 && echo yes || echo no)"
iconv -f WINDOWS-1252 -t UTF-8 "$I/work/Mahnung.txt" > "$I/work/Mahnung-utf8.txt"; echo "md5 of the report converted to UTF-8 by hand: $(md5 "$I/work/Mahnung-utf8.txt")"
echo "files with the bytes the program wrote (md5 $(md5 "$I/work/Mahnung.txt")) under the media directory or in the share: $(find "$I/media" "$C" -type f -exec md5sum {} + | grep -c "^$(md5sum < "$I/work/Mahnung.txt" | cut -c1-32)")"

section "B1.E2 the same report is saved into the share a second time"
cp "$I/work/Mahnung.txt" "$C/Mahnung Kopie.txt"; echo "$(now) the same bytes saved as 'Mahnung Kopie.txt'"
sleep 14; quiet 10; show; folder
echo "the file left in the share is now: md5 $(md5 "$C/Mahnung Kopie.txt") (the script has converted it in place)"
added() { grep -a "Adding $C/Mahnung Kopie.txt to the task queue" "$LOG" | sed -n "$1p" | cut -c2-20; }
again="never"; [ -n "$(added 2)" ] && again="after about $(($(date -u -d "$(added 2)" +%s) - $(date -u -d "$(added 1)" +%s))) s"
echo "times the consumer put 'Mahnung Kopie.txt' into the queue: $(grep -a -c "Adding $C/Mahnung Kopie.txt to the task queue" "$LOG"); the second time came $again"
echo "times the consumer was started since this instance was made: $(grep -a -c "Polling directory for changes" "$LOG")"
grep -a -h "Mahnung Kopie" "$LOG" | grep -a -E "Adding|Executing|ERROR|Consuming Mahnung" | strip | sed "s|$C/||g" | cut -c1-170

section "B1.E3 a copy of the report that is UTF-8 already"
cp "$I/work/Mahnung-utf8.txt" "$C/Mahnung UTF-8.txt"; sleep 12; quiet 10
q tasks | grep -E "UTF-8"; folder

section "B1.E4 a script that fails"
main_signal TERM qcluster; gone qcluster 15 > /dev/null; group_signal KILL qcluster
printf '#!/bin/sh\necho "converter: cannot reach the licence server" >&2\nexit 3\n' > "$I/failing.sh"; chmod +x "$I/failing.sh"
export PAPERLESS_PRE_CONSUME_SCRIPT=$I/failing.sh
worker_start 4; echo "worker started again with a pre-consume script that prints an error and exits with status 3"
n=$(log_lines); echo "Ein Brief, waehrend das Skript kaputt ist" > "$C/Brief.txt"; taken Brief.txt 20; quiet 10
show | grep -E "Brief"; log_since "$n" | grep -a -E "pre-consume|ERROR|WARNING|consumption finished" | strip | cut -c1-140
main_signal TERM qcluster; gone qcluster 15 > /dev/null; group_signal KILL qcluster
export PAPERLESS_PRE_CONSUME_SCRIPT=$I/to-utf8.sh
worker_start 4; echo "(worker started again with the conversion script, for the next question)"
