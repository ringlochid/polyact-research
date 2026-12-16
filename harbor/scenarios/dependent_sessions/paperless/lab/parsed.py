#!/usr/bin/env python3
"""Prints how the search index of a paperless instance reads a full-text query: the query its parser makes of the
words, built the way paperless builds it (the fields content, title, correspondent, tag and type). Run from
/app/src with the instance's PAPERLESS_ variables set.

    parsed.py <query>...
"""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paperless.settings")
import django  # noqa: E402

django.setup()
from whoosh.qparser import MultifieldParser  # noqa: E402
from whoosh.qparser.dateparse import DateParserPlugin  # noqa: E402

from documents import index  # noqa: E402

ix = index.open_index()
parser = MultifieldParser(["content", "title", "correspondent", "tag", "type"], ix.schema)
parser.add_plugin(DateParserPlugin())
for text in sys.argv[1:]:
    print("%r is searched as: %s" % (text, parser.parse(text)))
