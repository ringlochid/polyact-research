#!/bin/bash
# Reference for A1: which of the files that other programs save into the share become documents, and with what
# text. Its own instance, "exports" (same configuration as the office's), kept for A2 and A3; the sample files stay
# in /tmp/lab/exports/samples for A2 and B2. About a minute.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/a1.txt") 2>&1
redis_on
use exports 2
fresh
office corrected
S=$I/samples
strip() { sed 's/^\[[^]]*\] //'; }

section "A1.E0 the sample files, as the programs save them"
python3 "$SRC/lab/samples.py" "$S"
echo "what the type detection that paperless uses (libmagic) says about each:"
(cd "$S" && for name in *; do printf '  %-18s %s\n' "$name" "$(python3 -c 'import magic, sys; print(magic.from_file(sys.argv[1], mime=True))' "$name")"; done)
worker_start 4; consumer_start 4

section "A1.E1 all of them are saved into the share"
cp "$S"/* "$C/"; echo "$(now) seven files copied into the share"; sleep 12; quiet 15
show; folder

section "A1.E2 the reports in a Windows encoding and in UTF-16"
q tasks | grep -E "Bericht alt|Etiketten"
grep -a -h -E "Bericht alt|Etiketten" "$LOG" | grep -E "ERROR" | strip | cut -c1-170 | LC_ALL=C sort -u

section "A1.E3 the two kinds of .csv"
q tasks | grep -E "csv"; show | grep "Umsaetze"

section "A1.E4 the saved e-mail"
q tasks | grep -E "Mail"

section "A1.E5 the till's file: empty at first, filled later"
: > "$C/Kasse.txt"; echo "$(now) Kasse.txt created, empty"; sleep 10
q tasks | grep -E "Kasse"
printf 'Kassenabschluss\nBar: 311,20 EUR\nKarte: 540,00 EUR\n' >> "$C/Kasse.txt"; n=$(out_lines consumer); echo "$(now) the till has written its content into Kasse.txt"
sleep 14; echo "$(now) 14 s later: lines in the consumer's output since then: $(out_since consumer "$n" | wc -l)"; echo "task records for Kasse.txt: $(q tasks | grep -c "Kasse")"; folder

section "A1.E6 the report with a byte-order mark"
show | grep "Bericht neu"
echo "first characters of the stored text: $(cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/firstchars.py" "Bericht neu")"
