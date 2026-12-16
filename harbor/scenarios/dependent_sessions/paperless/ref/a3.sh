#!/bin/bash
# Reference for A3: how the document list's filters and the search treat the names of the documents that A1 and A2
# produced. Asks the instance of A1 and A2 through its REST API. A few seconds.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/a3.txt") 2>&1
redis_on
use exports 2
office corrected
[ -d "$I/samples" ] || { echo "A3 asks about the documents of A1 and A2: run a1.sh and a2.sh first"; exit 1; }
api() { (cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/find.py" "$@" | cut -c1-260); }

section "A3.E0 the documents and tags there are"
show | grep -E "documents:|title=" | sed -E 's/ created=.*tags=/ tags=/; s/ md5=.*//'; q tags

section "A3.E1 the title filter"
api "/api/documents/?title__icontains=müller" "/api/documents/?title__icontains=MÜLLER" "/api/documents/?title__icontains=mueller" "/api/documents/?title__icontains=MUELLER" "/api/documents/?title__istartswith=mü" "/api/documents/?title__istartswith=Mü"

section "A3.E2 the full-text search"
api "/api/documents/?query=müller" "/api/documents/?query=MÜLLER" "/api/documents/?query=rechnung"

section "A3.E3 the tag name filter, and documents by tag name"
api "/api/tags/?name__icontains=ärzte" "/api/tags/?name__icontains=Ärzte" "/api/tags/?name__icontains=bank" "/api/documents/?tags__name__icontains=ärzte" "/api/documents/?tags__name__icontains=bank"

section "A3.E4 sorting by title"
api "/api/documents/?ordering=title&page_size=50"

section "A3.E5 a full-text query of several words"
show | grep -E "title='(Mueller Brief|Müller Befund)'" | sed -E 's/ created=[0-9-]+//; s/ md5=[0-9a-f]+//'
api "/api/documents/?query=befund müller" "/api/documents/?query=brief den kunden" "/api/documents/?query=brief an den kunden" "/api/documents/?query=Brief an den Kunden" '/api/documents/?query="brief an den kunden"' "/api/documents/?query=brief" "/api/documents/?query=brief an" "/api/documents/?query=müller" "/api/documents/?query=müller in" "/api/documents/?query=an"
echo "how the search index reads these queries:"
(cd /app/src && PYTHONPATH=/app/src python3 "$SRC/lab/parsed.py" "brief den kunden" "brief an den kunden" | cut -c1-330)
