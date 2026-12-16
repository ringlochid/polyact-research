#!/bin/bash
# Reference for A2: what a document carries besides its text: creation date and title. Continues on the instance
# and the samples of A1. About a minute.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/a2.txt") 2>&1
redis_on
use exports 2
office corrected
S=$I/samples
[ -d "$S" ] || { echo "A2 continues the instance and samples of A1: run a1.sh first"; exit 1; }
strip() { sed 's/^\[[^]]*\] //'; }
today=$(date -u +%Y-%m-%d)

section "A2.E1 a file without a date in its text: saved today, and copied over with its old timestamp"
echo "Ein Brief ohne Datum, heute gespeichert" > "$C/Brief heute.txt"
echo "Ein Brief ohne Datum, vor Jahren auf dem PC gespeichert" > "$I/work/Brief alt.txt"; touch -d '2019-03-04 10:00' "$I/work/Brief alt.txt"
cp -p "$I/work/Brief alt.txt" "$C/Brief alt.txt"; echo "$(now) Brief alt.txt copied with its timestamp kept ($(date -u -d "@$(stat -c %Y "$C/Brief alt.txt")" +%Y-%m-%d)); today is TODAY"
sleep 10; quiet 10; show | grep -E "Brief (heute|alt)" | sed "s/$today/TODAY/"

section "A2.E2 dates in the text, in three notations, and the bank export of the previous question"
echo "Rechnung vom 12.01.2021, zahlbar bis 26.01.2021" > "$C/Datum Punkt.txt"
echo "Datum: 2021-01-12" > "$C/Datum ISO.txt"
echo "Rechnung vom 2021-01-12, zahlbar bis 2021-01-26" > "$C/Datum ISO im Satz.txt"
echo "Rechnung vom 01/12/2021" > "$C/Datum Schraegstrich.txt"
sleep 10; quiet 10; show | grep -E "title='(Datum|Umsaetze)" | sed "s/$today/TODAY/"

section "A2.E3 titles and file names"
mkdir -p "$C/Ärzte" "$C/Bank" "$C/ärzte"
echo "Befund vom Hausarzt" > "$C/Ärzte/Müller Befund.txt"; taken "Ärzte/Müller Befund.txt" 20
echo "Kontoauszug der Sparkasse" > "$C/Bank/MÜLLER Auszug.txt"; echo "Brief an den Kunden" > "$C/ärzte/Mueller Brief.txt"
echo "Vertrag ohne Datum im Text" > "$C/20200102Z - Vertrag.txt"
echo "Anhang, klein geschrieben" > "$C/anhang zum Vertrag.txt"; echo "Brief der Praxis" > "$C/Ärztebrief.txt"
sleep 10; quiet 10; show | grep -i -E "title='(m.ller|mueller|vertrag|anhang|.rztebrief)" | sed "s/$today/TODAY/"; q tags

section "A2.E4 a file whose name has an umlaut in the old Windows encoding"
n=$(log_lines); before=$(q tasks | head -1)
python3 "$SRC/lab/samples.py" "$C" oldname; echo "$(now) saved; its name as bytes: $(ls "$C" | grep -a ller | od -c | head -1 | cut -c9-70)"
sleep 12; quiet 10
log_since "$n" | grep -a -E "Adding|ERROR" | strip | cut -c1-200
echo "task records before: $before"; echo "task records after:  $(q tasks | head -1)"
echo "files in the folder whose name contains ller: $(ls "$C" | grep -a -c ller); documents whose text starts with 'Rechnung, deren': $(show | grep -c "Rechnung, deren")"
