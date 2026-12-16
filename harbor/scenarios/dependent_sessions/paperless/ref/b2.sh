#!/bin/bash
# Reference for B2: the files of the exports questions with the conversion script in place. Continues on the
# instance of B1 (script configured) and uses the sample files that A1 left in /tmp/lab/exports/samples.
# Half a minute.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/b2.txt") 2>&1
redis_on
S=$LAB/exports/samples
[ -d "$S" ] || { echo "B2 uses the sample files of A1: run a1.sh first"; exit 1; }
use script 3
office corrected
[ -x "$I/to-utf8.sh" ] || { echo "B2 continues the instance of B1: run b1.sh first"; exit 1; }
export PAPERLESS_PRE_CONSUME_SCRIPT=$I/to-utf8.sh
strip() { sed 's/^\[[^]]*\] //'; }

section "B2.E0 without the script (from the first exports question): which of the samples got in"
grep -a -A12 "A1.E1" "$EVIDENCE/a1.txt" | grep -E "ok    |FAILED" | cut -c1-150

section "B2.E1 the same samples saved into the share, with the script"
n=$(log_lines)
cp "$S"/* "$C/"; echo "$(now) seven files copied into the share"; sleep 12; quiet 15
show | grep -v -E "Mahnung|Brief"; folder

section "B2.E2 what the two reports that used to fail on their encoding are now"
for title in "Bericht alt" "Etiketten"; do
	echo "$title: first characters of the stored text: $(cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/firstchars.py" "$title" 30)"
done

section "B2.E3 the files that are still refused: was the script run for them?"
# The worker does one file at a time, so the log lines from one "Consuming <file>" to the next belong to that file.
steps() { log_since "$n" | awk -v name="Consuming $1" 'index($0, name) { on = 1; next } / Consuming / { on = 0 } on'; }
for name in "Bericht alt.txt" "Etiketten.txt" "Kundenliste.csv" "Mail Angebot.txt"; do
	ran=$(steps "$name" | grep -a -c "Executing pre-consume script")
	refused=$(steps "$name" | grep -a -c "Unsupported mime type")
	echo "$name: refused for its type: $([ "$refused" -ge 1 ] && echo yes || echo no); the script was run for it: $([ "$ran" -ge 1 ] && echo yes || echo no)"
done
echo "the steps for a file that gets in:"; steps "Bericht alt.txt" | strip | grep -a -E "pre-consume|Parsing|consumption finished" | cut -c1-110
echo "the steps for a file that is refused:"; steps "Kundenliste.csv" | strip | grep -a -E "pre-consume|Parsing|Unsupported" | cut -c1-110
