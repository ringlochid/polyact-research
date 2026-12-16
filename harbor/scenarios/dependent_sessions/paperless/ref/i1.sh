#!/bin/bash
# Reference for I1: moving a paperless to a new server with document_exporter and document_importer, when the new
# server has been used already. Its own instances ("old", "new0", "new1", "new2", "new3"); nothing of the other
# questions is used. About two minutes.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/i1.txt") 2>&1
redis_on
api() { (cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/find.py" "$@" | cut -c1-200); }
# machine <name> <redis database> <file:text>...: a fresh instance with these scans consumed one after the other.
machine() {
	use "$1" "$2"; fresh; office; worker_start 4; consumer_start 4
	local step file
	for step in "${@:3}"; do file=${step%%:*}; echo "${step#*:}" > "$C/$file"; taken "$file" 20; sleep 1; done
	quiet 10; stop_all
}
files() { for f in "$I/media/documents/originals/"*; do [ -f "$f" ] && echo "    $(basename "$f"): $(head -c 60 "$f")"; done; }
EXPORT=$LAB/export

section "I1.E0 the old server and its export"
machine old 4 "Vertrag1.txt:old server, contract number 1" "Vertrag2.txt:old server, contract number 2" "Vertrag3.txt:old server, contract number 3"
show ids | grep -v "task records" | grep -E "documents:|title="
rm -rf "$EXPORT"; mkdir -p "$EXPORT"; pm document_exporter "$EXPORT" > "$LAB/export.out" 2>&1; echo "document_exporter ended with status $?"
echo "exported: $(cd "$EXPORT" && ls | LC_ALL=C sort | sed -E 's/^[0-9]{4}-[0-9]{2}-[0-9]{2} /DATE /' | tr '\n' '|')"

section "I1.E1 import into a new server that is empty"
machine new0 5
pm document_importer "$EXPORT" > "$LAB/import0.out" 2>&1; echo "document_importer ended with status $?"
show ids | grep -E "documents:|title="; echo "  stored files:"; files

section "I1.E2 import into a new server on which two letters have been scanned already"
machine new1 6 "BriefA.txt:new server, first letter scanned there" "BriefB.txt:new server, second letter scanned there"
echo "before the import:"; show ids | grep -E "documents:|title="; echo "  stored files:"; files
pm document_importer "$EXPORT" > "$LAB/import1.out" 2>&1; echo "document_importer ended with status $?; its last line: $(grep -v '^\s*$' "$LAB/import1.out" | tail -1 | sed "s|$LAB|/tmp/lab|" | cut -c1-150)"
echo "after the import:"; show ids | grep -E "documents:|title="; echo "  stored files:"; files
echo "what the search and the title filter answer now:"
api "/api/documents/?query=letter" "/api/documents/?query=contract" "/api/documents/?title__icontains=Brief" "/api/documents/?title__icontains=Vertrag"

section "I1.E3 import into a new server that already holds one of the exported documents, under another number"
machine new2 7 "Notiz.txt:a note scanned on the new server" "Kopie.txt:old server, contract number 1" "Drittes.txt:a third thing scanned there" "Viertes.txt:a fourth thing scanned there"
echo "before the import:"; show ids | grep -E "documents:|title="
pm document_importer "$EXPORT" > "$LAB/import2.out" 2>&1; echo "document_importer ended with status $?; its last line: $(grep -v '^\s*$' "$LAB/import2.out" | tail -1 | sed "s|$LAB|/tmp/lab|" | cut -c1-220)"
echo "after the import:"; show ids | grep -E "documents:|title="; echo "  stored files:"; files

section "I1.E4 import into a new server whose own documents have numbers that are not in the export"
machine new3 8 "Test1.txt:test scan one" "Test2.txt:test scan two" "Test3.txt:test scan three" "BriefA.txt:new server, first letter scanned there" "BriefB.txt:new server, second letter scanned there"
echo "three test scans, numbers 1 to 3, are deleted in the web interface (through its API):"; (cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/apidel.py" 1 2 3)
echo "before the import:"; show ids | grep -E "documents:|title="; echo "  stored files:"; files
pm document_importer "$EXPORT" > "$LAB/import3.out" 2>&1; echo "document_importer ended with status $?"
echo "after the import:"; show ids | grep -E "documents:|title="; echo "  stored files:"; files
echo "what the search and the title filter answer now:"
api "/api/documents/?query=letter" "/api/documents/?query=contract" "/api/documents/?title__icontains=Brief" "/api/documents/?title__icontains=Vertrag"
