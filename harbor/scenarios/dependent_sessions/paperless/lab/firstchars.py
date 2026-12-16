#!/usr/bin/env python3
"""Prints the first characters of a document's stored text, escaped, so that invisible ones show. Run from /app/src
with the instance's PAPERLESS_ variables set.

    firstchars.py <title> [count]
"""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paperless.settings")
import django  # noqa: E402

django.setup()
from documents.models import Document  # noqa: E402

count = int(sys.argv[2]) if len(sys.argv) > 2 else 12
for document in Document.objects.filter(title=sys.argv[1]):
    print(ascii(document.content[:count]))
