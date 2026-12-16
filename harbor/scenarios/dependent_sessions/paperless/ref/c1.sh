#!/bin/bash
# Reference for C1: what paperless does with what the scanner writes into the share. The instance "office" is made
# here; its worker and consumer are left running, and the files it leaves in the folder are left there, for C2 and
# C3. About 2.5 minutes; the waits are paperless's own polling (every 5 s) and the slow writers.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/c1.txt") 2>&1
redis_on
use office 1
fresh
office
writer() { python3 "$SRC/lab/slowwrite.py" "$@"; }
strip() { sed 's/^\[[^]]*\] //'; }

section "C1.E0 the system"
echo "paperless $(cd /app/src && python3 -c 'from paperless import version; print(".".join(map(str, version.__version__)))'), SQLite, one task worker"
echo "PAPERLESS_CONSUMER_POLLING=5 PAPERLESS_CONSUMER_POLLING_DELAY=2 PAPERLESS_CONSUMER_POLLING_RETRY_COUNT=5 PAPERLESS_TASK_WORKERS=1"
echo "the share is $C; text files written the way the scanner writes stand in for scans"
worker_start 4; consumer_start 4
tail -1 "$I/consumer.out" | strip

section "C1.E1 a complete file"
echo "minutes of the board, complete" > "$C/SCAN0001.txt"; t=$SECONDS; echo "$(now) SCAN0001.txt written in one go"
taken SCAN0001.txt 20 && echo "$(now) the file is gone from the folder"
grep -h -E 'Waiting for file|Adding .* to the task queue|consumption finished|Deleting file' "$LOG" | strip | cut -c1-150
quiet 10; show

section "C1.E6 subfolders, before and after the correction of the configuration"
mkdir -p "$C/Bank"; echo "statement put into the subfolder Bank" > "$C/Bank/early.txt"; sleep 9
echo "$(now) without RECURSIVE and SUBDIRS_AS_TAGS, 9 s after the file was put into Bank/:"; folder
main_signal TERM consumer; gone consumer 10 > /dev/null
office corrected
echo "consumer started again with PAPERLESS_CONSUMER_RECURSIVE=true PAPERLESS_CONSUMER_SUBDIRS_AS_TAGS=true"
consumer_start 5; taken Bank/early.txt 20
for step in "bank/two.txt:statement two" "BANK/three.txt:statement three" "Ärzte/eins.txt:Befund eins" "ärzte/zwei.txt:Befund zwei" "ÄRZTE/drei.txt:Befund drei"; do
	file=${step%%:*}; mkdir -p "$C/$(dirname "$file")"; echo "${step#*:}" > "$C/$file"; echo "$(now) $file written"; taken "$file" 20; sleep 1
done
quiet 10; show | grep -E "statement|Befund"; q tags

section "C1.E2 a scan that is written for 20 seconds, a page a second"
n=$(out_lines consumer)
writer "$C/SCAN0002.txt" $(for p in $(seq 1 20); do printf '1:page_%s_of_the_long_scan ' "$p"; done); echo "$(now) the writer has closed SCAN0002.txt (20 pages)"
sleep 12
out_since consumer "$n" | strip
echo "$(now) 12 s after the writer finished:"; folder
touch "$C/SCAN0002.txt"; sleep 8; echo "$(now) 8 s after its modification time was set anew (touch):"; folder

section "C1.E3 a scan whose writer waits 12 seconds in the middle with the file open"
writer "$C/SCAN0003.txt" "1:page one" "1:page two" "12:page three, then the feeder is empty" "1:page four" "0:page five, the last"
echo "$(now) the writer has written five pages and closed the file"; folder
quiet 10; show | grep -E "SCAN0003|documents:"
echo "pages in the stored file of the document SCAN0003:"; cat "$I/media/documents/originals/"*.txt | grep -a -E '^page (one|two|three|four|five)' | sed 's/^/    /'

section "C1.E4 a scan saved under a name that is still in the folder"
echo "SCAN0002.txt, the 20-page scan that was given up in E2, is still in the folder: $(grep -c page_ "$C/SCAN0002.txt") pages, md5 $(md5sum < "$C/SCAN0002.txt" | cut -c1-8)"
echo "another scan, saved as SCAN0002 after the scanner's counter started again" > "$C/SCAN0002.txt"; n=$(out_lines consumer); echo "$(now) the scanner saves its next scan under the same name"
sleep 14; echo "$(now) 14 s later:"; folder; echo "lines in the consumer's output since then: $(out_since consumer "$n" | wc -l)"
echo "documents with the title SCAN0002: $(show | grep -c "title='SCAN0002'")"
echo "SCAN0002.txt now: $(grep -c page_ "$C/SCAN0002.txt") pages of the earlier scan, md5 $(md5sum < "$C/SCAN0002.txt" | cut -c1-8), content: $(cat "$C/SCAN0002.txt")"

section "C1.E5 names"
echo "a scan with an upper-case extension" > "$C/SCAN0005.TXT"; echo "a file without extension" > "$C/SCAN0006"; echo "a file still called .part" > "$C/SCAN0007.txt.part"
n=$(out_lines consumer); sleep 10; quiet 10
out_since consumer "$n" | strip | grep -v Enqueued | LC_ALL=C sort

section "C1.E7 what is in the folder at the end (left there, with worker and consumer running, for the next question)"
folder
