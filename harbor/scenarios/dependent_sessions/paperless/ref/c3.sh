#!/bin/bash
# Reference for C3: what the tests of C1 and C2 left behind, and which of the incidents can still be seen in
# paperless's records. Only looks at the instance of C1 and C2, and processes one more scan. Half a minute.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/c3.txt") 2>&1
redis_on
use office 1
office corrected
[ -f "$I/work/report1.pdf" ] || { echo "C3 looks at what C1 and C2 left: run c1.sh and c2.sh first"; exit 1; }
count() { grep -a -c -- "$1" "$2" 2> /dev/null; }
names() { sed -E 's/paperless-[a-z0-9_]{8}/paperless-XXXXXXXX/g; s/ocrmypdf\.io\.[a-z0-9_]{8}/ocrmypdf.io.XXXXXXXX/g'; }

section "C3.E1 working files of the OCR job that was interrupted by the kill"
echo "scratch directory ($PAPERLESS_SCRATCH_DIR): $(ls "$I/scratch" | names | tr '\n' ' ')"
echo "system temporary directory: $(ls /tmp | grep ocrmypdf | names | tr '\n' ' ')"
for d in "$I"/scratch/paperless-*; do echo "what the directory in the scratch directory holds: $(find "$d" -mindepth 1 | wc -l) files"; done
for d in /tmp/ocrmypdf.io.*; do
	echo "what the directory in the system temporary directory holds: $(find "$d" -mindepth 1 | wc -l) files, $(du -sk "$d" | cut -f1) KB: work files of the interrupted OCR, page images among them ($(ls "$d" | grep -c rasterize.png) of the 40 pages had been turned into images), and a link to the scan in the share ($(readlink "$d/origin" | sed "s|$C/||"))"
	echo "it holds more than 1 MB: $([ "$(du -sk "$d" | cut -f1)" -gt 1024 ] && echo yes || echo no)"
done
echo "one more scan is processed now:"; echo "a note scanned on Monday" > "$C/monday.txt"; taken monday.txt 20; quiet 10; show | grep monday
echo "scratch directory afterwards: $(ls "$I/scratch" | names | tr '\n' ' '); system temporary directory: $(ls /tmp | grep ocrmypdf | names | tr '\n' ' ')"
echo "report1.pdf was consumed later, after the consumer restart; its record: $(q tasks | grep report1)"

section "C3.E2 the scan that was cut short by the writer's pause (SCAN0003 of the first question)"
q tasks | grep SCAN0003
echo "lines about SCAN0003 in paperless's log with ERROR or WARNING: $(grep -a 'SCAN0003' "$LOG" | grep -c -E 'ERROR|WARNING'); in the consumer's output: $(grep -a 'SCAN0003' "$I/consumer.out" | grep -c -E 'ERROR|WARNING')"
show | grep "title='SCAN0003'"

section "C3.E3 the letters that were waiting when the worker was killed (k1 to k4)"
once=0; twice=0
for n in 1 2 3 4; do
	queued=$(count "Adding $C/k$n.txt to the task queue" "$LOG")
	[ "$queued" = 1 ] && once=$((once + 1)); [ "$queued" = 2 ] && twice=$((twice + 1))
done
echo "letters put into the queue once: $once; twice (the second time at the consumer restart): $twice"
echo "task records for these four letters: $(q tasks | grep -c -E "k[1-4]\.txt"), all successful: $(q tasks | grep -E "k[1-4]\.txt" | grep -c "ok  ")"
echo "(a letter put into the queue twice was lost with the killed worker the first time; that first time left no record, neither successful nor failed)"

section "C3.E4 the scan that was given up as still changing, and the scan that replaced it under the same name"
echo "consumer output about SCAN0002: $(grep -a 'SCAN0002' "$I/consumer.out" | sed 's/^\[[^]]*\] //' | grep -E 'ERROR' | cut -c1-140)"
echo "SCAN0002.txt was put into the queue $(count "Adding $C/SCAN0002.txt to the task queue" "$LOG") time(s) in all: at the consumer restart of the second question"
show | grep "title='SCAN0002'" | sed -E "s/ md5=[0-9a-f]+//"
echo "documents that contain a page of the 20-page scan: $(show | grep -c page_1_of_the_long_scan)"

section "C3.E5 failed task records"
q tasks | grep -E "FAILED|task records"

section "C3.E6 the folder now"
folder
