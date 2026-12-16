#!/bin/bash
# Reference for C2: scans in processing or waiting when the worker or the consumer is stopped, killed and started
# again. Continues on the instance of C1 with its processes and the files C1 left in the folder. About 3 minutes,
# most of it OCR of the long scans (30 and 40 pages) that keep the worker busy.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/c2.txt") 2>&1
redis_on
use office 1
office corrected
strip() { sed 's/^\[[^]]*\] //'; }
alive "$(cat "$I/consumer.pid" 2> /dev/null)" || { echo "C2 continues the instance of C1: run c1.sh first"; exit 1; }
# long <name> <pages> <words>: a scan without text in it; OCR keeps the worker busy for about half a second a page.
long() { python3 "$SRC/lab/mkscan.py" "$I/work/$1.pdf" "$2" "$3" && cp "$I/work/$1.pdf" "$C/$1.pdf" && seen "Consuming $1.pdf" 40; echo "$(now) $1.pdf ($2 pages) is in OCR"; }
processed() { echo "letters $1*.txt that have become documents: $(show | grep -c -E "title='$1[1-9]'") of $2"; }
letters() { local n; for n in $(seq 1 "$2"); do echo "letter $n waiting behind the $3" > "$C/$1$n.txt"; done; sleep 9; echo "$(now) $2 letters ($1*.txt) put into the folder 9 s ago; $(q tasks | head -1 | sed 's/.*; //')"; }
left() { echo "$1: still in the folder $(cd "$C" && ls | grep -c -E "$2") of $3"; }

section "C2.E0 where the first question left things"
folder

section "C2.E1 the worker is killed (the whole service at once, as on a power cut) with one scan in OCR and four waiting"
long report1 40 "Annual report of the allotment society"
letters k 4 "annual report"
group_signal KILL qcluster; echo "$(now) worker killed"; sleep 1
worker_start 4; quiet 15
echo "$(now) the worker has been running again for some seconds:"
echo "report1 has become a document: $(show | grep -c "title='report1'") of 1"; processed k 4; left "report1.pdf" '^report1.pdf$' 1; left "letters" '^k[1-4].txt$' 4
[ "$(cd "$C" && ls | grep -c -E '^k[1-4].txt$')" -ge 1 ] && echo "at least one waiting letter was not processed after the worker came back: yes"

section "C2.E2 the consumer is started again"
n=$(out_lines consumer); main_signal TERM consumer; gone consumer 10 > /dev/null; consumer_start 5
out_since consumer "$n" | strip | grep -v Enqueued | LC_ALL=C sort
taken report1.pdf 90; quiet 20
echo "$(now) after that:"; show | grep -E "title='(report1|k[1-4]|SCAN0002)'" | sed -E "s/ md5=[0-9a-f]+//"; folder

section "C2.E3 SIGTERM to the worker's main process with one scan in OCR and four waiting"
long report2 30 "Second report, of the choir"
letters t 4 "choir report"
n=$(out_lines qcluster); main_signal TERM qcluster; echo "$(now) SIGTERM sent"; gone qcluster 40
out_since qcluster "$n" | grep -E 'stopping|stopped|Processed|processing \[' | sed 's/^[0-9:]* //' | cut -c1-120
echo "report2 has become a document: $(show | grep -c "title='report2'") of 1"; processed t 4; left "letters" '^t[1-4].txt$' 4
echo "the worker is then killed and a new one started:"
group_signal KILL qcluster; sleep 1; worker_start 4; quiet 15
processed t 4; left "letters" '^t[1-4].txt$' 4
[ "$(cd "$C" && ls | grep -c -E '^t[1-4].txt$')" -ge 1 ] && echo "at least one waiting letter was not processed although the worker was stopped with SIGTERM and replaced: yes"

section "C2.E4 the consumer is started again while one scan is in OCR and three wait in the queue"
long report3 40 "Third report, of the fire brigade"
letters r 3 "fire brigade report"
n=$(out_lines consumer); main_signal TERM consumer; gone consumer 10 > /dev/null; consumer_start 5
out_since consumer "$n" | strip | grep -v Enqueued | LC_ALL=C sort
taken report3.pdf 90; quiet 30
echo "$(now) after everything has been worked off:"; processed r 3; processed t 4; echo "documents with the title report3: $(show | grep -c "title='report3'")"
q tasks | grep -E "report3|r[1-3]\.txt"; folder
