#!/usr/bin/env python3
"""Reads a paperless instance through Django. Run from /app/src with the instance's PAPERLESS_ variables set.

    pq.py docs [ids]            the documents: title, created, tags, checksum, first words (ids: with numbers)
    pq.py tasks                 the task records for documents, the queue's length
    pq.py tags | correspondents the names
    pq.py tag <name> | doctype <name>                   creates one
Several commands can follow each other, separated by "--".
"""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paperless.settings")
import django  # noqa: E402

django.setup()

from django_q.brokers import get_broker  # noqa: E402
from django_q.models import Task  # noqa: E402
from documents.models import Correspondent, Document, DocumentType, Tag  # noqa: E402


def docs(args):
    """With the argument "ids" the documents are listed by number; otherwise by title, without numbers, so that
    the listing does not depend on which of several files paperless happened to take first."""
    by_id = "ids" in args
    rows = Document.objects.order_by("id" if by_id else "title", "checksum")
    print("documents: %d" % rows.count())
    for d in rows:
        words = " ".join((d.content or "").split())
        print("  %stitle=%r created=%s tags=%s md5=%s chars=%d text=%r" % (
            "#%d " % d.id if by_id else "", d.title, d.created.strftime("%Y-%m-%d"),
            sorted(t.name for t in d.tags.all()), d.checksum[:8], len(d.content or ""), words[:64]))


def tasks(args):
    """The records of document tasks (the scheduled housekeeping tasks are left out), sorted by file name."""
    rows = [t for t in Task.objects.all() if t.func.endswith("consume_file")]
    lines = []
    for t in rows:
        result = " ".join(str(t.result).split())
        if "Traceback" in result:
            result = result.split("Traceback")[0]
        result = result.split(" : ")[0]
        if t.success:
            result = "Success"
        lines.append("  %s %-26s %s" % ("ok    " if t.success else "FAILED", (t.name or "")[:26], result[:150]))
    print("task records for documents: %d (failed: %d); waiting in the queue: %d" % (
        len(rows), len([t for t in rows if not t.success]), get_broker().queue_size()))
    for line in sorted(lines, key=lambda line: (line[9:35], line[:8] != "  ok    ")):
        print(line)


def names(model):
    def show(args):
        print("%s: %s" % (model.__name__.lower() + "s", sorted(model.objects.values_list("name", flat=True))))
    return show


def make(model):
    def create(args):
        model.objects.get_or_create(name=args[0])
    return create


COMMANDS = {"docs": docs, "tasks": tasks, "tags": names(Tag), "correspondents": names(Correspondent),
            "tag": make(Tag), "doctype": make(DocumentType)}

if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    group = []
    for word in sys.argv[1:] + ["--"]:
        if word == "--":
            if group:
                COMMANDS[group[0]](group[1:])
            group = []
        else:
            group.append(word)
