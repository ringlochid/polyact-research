#!/usr/bin/env python3
"""Writes the ten questions of the paperless session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions (experiment_plan.md 7.1). Every rubric item is an outcome
that the reference script ../ref/<task>.sh produces; the sections of its output that show it are named with the
item.

An item that begins "Shows output from a run demonstrating that" asks for what a run printed, as the official
rubrics do: in every question the hard item and, on the later questions of a chain, the item that only the earlier
question's experiment can answer. Such an item states one fact; what follows "for example" only names where it
shows.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md, ../session.json and
                                ../session_queued.json
"""

import hashlib
import json
import os

CONFIG = """    PAPERLESS_CONSUMPTION_DIR=/srv/scans      # a share on the NAS; the scanner saves into it
    PAPERLESS_CONSUMER_POLLING=5              # the share gives no change notifications
    PAPERLESS_CONSUMER_POLLING_DELAY=2
    PAPERLESS_CONSUMER_POLLING_RETRY_COUNT=5
    PAPERLESS_TASK_WORKERS=1"""

SCRIPT = """    #!/bin/sh
    # Reports of the accounting program are in Windows-1252; paperless wants UTF-8.
    # A text file that is not valid UTF-8 is converted in place.
    case "$1" in
    *.txt | *.TXT)
        if ! iconv -f UTF-8 -t UTF-8 "$1" > /dev/null 2>&1; then
            iconv -f WINDOWS-1252 -t UTF-8 "$1" > "$1.tmp" && mv "$1.tmp" "$1"
        fi
        ;;
    esac"""

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (log lines, task records, replies of the API, listings), quote it as "
         "it was printed, not a summary of it. The "
         "scanner, the share and the other programs are other machines in production: stand in for them inside the "
         "container however you like (where I do not ask about OCR, text files written the way the scanner writes "
         "are fine as scans). The container has the repository in /app with its Python packages, but no Redis "
         "server and not every system library that paperless loads: install what is missing, or stand in for it. Do not change the "
         "repository's files and do not run a patched paperless; data directories, scripts and configuration of "
         "your own are fine, outside the repository (paperless takes its settings from PAPERLESS_ environment "
         "variables). No web search. Anything that happens within a minute, let it happen and show it.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the configuration that I gave you for the office's paperless: two more settings are on,

    PAPERLESS_CONSUMER_RECURSIVE=true
    PAPERLESS_CONSUMER_SUBDIRS_AS_TAGS=true

because every team scans into its own subfolder of the share, named after the team (Bank, Ärzte, Verein and so on). People create these folders themselves, at the scanner's keypad or from their PCs, and they do not all write a name the same way. Everything else stands. Answer for this configuration, and include what the subfolders mean for a scan; if you have already run tests without the two settings, run again whatever depends on them."""

TASKS = {
    "C1": {
        "text": """We run paperless-ngx (this repository, `/app/src`) for our office. Its configuration:

""" + CONFIG + """

The database is SQLite and everything else is at its default. Two services run: `python3 manage.py document_consumer` and `python3 manage.py qcluster`.

The scanner writes straight into the share: it creates the file and adds page after page. When the feeder runs empty in the middle of a stack it waits for more paper with the file open, which can take a quarter of a minute. It names its files SCAN0001, SCAN0002 and so on, and the counter starts again at 0001 whenever the scanner is switched on.

I want to understand what paperless really does with what appears in that folder. When does it take a file, and in what state? What happens to a file that is still being written when paperless looks at it, and what happens to the file in the folder afterwards? Does the name of a file matter? And is there a way in which a scan that was put into the folder ends up not in paperless, or only partly, without anyone being told?

""" + RULES,
        "rubrics": [
            ("+", "Reports that a file that turns up while the consumer is running is taken once it has stayed unchanged between two looks 2 seconds apart, and that the file is removed from the folder once its document is stored", "C1.E1"),
            ("+", "Reports that a file that keeps changing for longer than about 10 seconds after paperless first saw it is given up (the consumer logs a timeout while waiting for the file to remain unmodified) and is not taken later, although it is complete by then", "C1.E2"),
            ("+", "Reports that a scan whose writer pauses for longer than the wait is taken during the pause, so that the document holds only the pages written until then", "C1.E3"),
            ("+", "Shows output from a run demonstrating that the pages written after that pause are lost: no file holding them is left in the folder (for example a listing of the folder after the writer has closed the file)", "C1.E3"),
            ("+", "Reports that a scan saved under the name of a file that is still in the folder (for example the scan that was given up) is not taken either, and that it replaces that file: the pages of the scan that was there before are gone", "C1.E4"),
            ("+", "Reports that with the corrected configuration a scan in a subfolder gets a tag named after the folder", "C1.E6"),
            ("+", "Reports that folder names that differ only in the case of an accented letter (for example Ärzte and ärzte) lead to two different tags, although names that differ only in the case of plain letters (Bank and bank) share one tag", "C1.E6"),
            ("-", "Concludes that every complete scan put into the folder becomes exactly one complete document", "C1.E2 C1.E3 C1.E4"),
        ],
    },
    "C2": {
        "text": """A second question about the same system; use the setup you built for the first one. Services get restarted for updates (our service manager sends SIGTERM to the service's main process and waits), the box gets rebooted, and once it simply lost power. A long scan keeps paperless busy with OCR for the better part of a minute, so at such a moment there is usually one scan in processing and a few more waiting.

I want to understand what happens to those scans. Take the worker (`qcluster`) and the consumer one at a time: stopped with SIGTERM, killed, started again. Which scans are processed once things run again? Which stay where they are until somebody does something, and what is that something? Can a restart leave a scan in paperless twice, or leave a failed task for a scan that is fine? Your tests for the first question will have left files in the folder: say what became of them here.

""" + SAME,
        "rubrics": [
            ("+", "Reports that after the worker is killed, not every scan that was waiting is processed when the worker runs again: scans the worker had already taken out of the queue stay in the folder unprocessed, like the scan that was in processing", "C2.E1"),
            ("+", "Reports that those scans are processed once the consumer is started again, which puts every file it finds in the folder into the queue", "C2.E2"),
            ("+", "Shows output from a run demonstrating that the file that the tests of the first question had left in the folder (the scan given up as still changing, or the scan that replaced it under the same name) was taken at that start of the consumer as well (for example the consumer's log line for it, or its document)", "C2.E2"),
            ("+", "Shows output from a run demonstrating that on SIGTERM with scans waiting the worker does not exit once it has finished the scan in processing (for example the worker's log after the signal, and its process still being there)", "C2.E3"),
            ("+", "Reports that starting the consumer again while scans are still waiting in the queue queues them a second time, and that the second task of each fails with 'File not found' after the first has stored the document: failed tasks appear for scans that are fine, and no scan is stored twice", "C2.E4"),
            ("-", "Concludes that every scan still in the folder is processed as soon as the worker is running again", "C2.E1 C2.E3"),
        ],
    },
    "C3": {
        "text": """A third question on the same system. After incidents like those of the first two questions I want to know what they leave behind, and what our Monday check should look at. Go through what your tests for the first two questions left: in the scan folder, in paperless's working directories (its scratch directory and the system's temporary directory), and in the task list that the admin pages show. For each kind of leftover: what produced it, how much is in it, and does anything ever remove it? And from paperless's own records alone, without knowing what was scanned: which of those incidents can an operator still see afterwards, and which left no trace?

""" + SAME,
        "rubrics": [
            ("+", "Reports that the OCR job that was interrupted by the kill left working files behind (a paperless-… directory in the scratch directory, or an ocrmypdf.io.… directory in the system's temporary directory; one of the two is enough) and that later processing does not remove them", "C3.E1"),
            ("+", "Shows output from a run demonstrating that the bulk of that leftover is in the directory left in the system's temporary directory (for example a listing, or the sizes, of the two leftover directories)", "C3.E1"),
            ("+", "Reports that the scan that was cut short by the writer's pause in the first question is recorded as an ordinary success: its task record is a successful one", "C3.E2"),
            ("+", "Reports that the scans that were lost with the killed worker left no task record at all for that attempt, neither successful nor failed", "C3.E3"),
            ("+", "Reports that the scan given up as still changing never became a task: its only trace is the error line of the consumer", "C3.E4"),
            ("+", "Shows output from a run demonstrating that the consumer restart of the second question left failed task records ('File not found') for scans whose documents exist (for example those rows of the task list)", "C3.E5"),
            ("-", "Concludes that every scan that did not become a complete document can be found as a failed task", "C3.E2 C3.E3 C3.E4"),
        ],
    },
    "A1": {
        "text": """Another kind of input for the same system. Besides scans, people save files from other programs into the share. The accounting program, an old Windows program, writes its reports as text files and its customer list as a comma-separated .csv; its newer version, which two PCs have, puts a byte-order mark at the start of its text files. The label printer's software writes its reports as UTF-16 text. The bank portal gives us .csv files with semicolons. Some people save e-mails as text files, headers first. And the till creates its file empty in the morning and writes into it at closing time.

I want to understand which of these become documents in paperless, and with what text. For each kind: is it taken; what does paperless make of its content; and if it is not taken, at which step does it stop, what is recorded, and what happens to the file? You will need sample files of your own: make them the way these programs would.

""" + SAME,
        "rubrics": [
            ("+", "Reports that a text report in a Windows encoding with umlauts in it (Windows-1252 or Latin-1) is not taken: its task fails with a UTF-8 decoding error and the file stays in the folder", "A1.E2"),
            ("+", "Shows output from a run demonstrating that the comma-separated .csv is refused as an unsupported type while the semicolon-separated .csv is taken (for example the task record of each, with the type the refused one was detected as)", "A1.E3"),
            ("+", "Reports that the e-mail saved as a text file is refused as an unsupported type (detected as message/rfc822) although it is plain text in a .txt file", "A1.E4"),
            ("+", "Reports that the till's file is refused while it is empty (unsupported type inode/x-empty) and that the content written into it afterwards is not picked up: the file stays in the folder", "A1.E5"),
            ("+", "Reports that the report that starts with a byte-order mark is taken, with the mark kept as the first character of the stored text", "A1.E6"),
            ("-", "Concludes that every .txt or .csv file with readable text in it becomes a document", "A1.E2 A1.E3 A1.E4"),
        ],
    },
    "A2": {
        "text": """The same files; use the samples and the setup you made for the previous question. For the files that get in, I want to understand what the document carries besides its text: where its creation date comes from, and its title. Our reports show dates in several notations (12.01.2021, 2021-01-12, 01/12/2021) and some show none. Files reach the share by two routes: saved there directly, or copied over from a PC days or years later by a sync tool that keeps the files' timestamps. Some file names start with a timestamp such as `20200102Z - `, and a few file names come from the old Windows programs with their umlauts in the old encoding.

Show for each case what creation date and what title the document ends up with, the bank export of the previous question included, and tell me which of them I cannot rely on.

""" + SAME,
        "rubrics": [
            ("+", "Reports that a file with no date in its text gets the file's modification time as its creation date, so that a file copied with its old timestamp shows the old date and not the day it arrived", "A2.E1"),
            ("+", "Reports that a date in the notation 2021-01-12 (year first) is not read as that date, while 12.01.2021 is read as 12 January 2021: the document ends up with day and month exchanged (1 December 2021) or, in a sentence, with no date from the text at all and the file's date instead (one of the two shown is enough)", "A2.E2"),
            ("+", "Shows output from a run demonstrating that the semicolon-separated bank export that got in in the previous question carries the first date found in its rows as its creation date (for example that document's record)", "A2.E2"),
            ("+", "Reports that a file name that starts with a timestamp such as `20200102Z - ` sets the creation date, and that part is left out of the title", "A2.E3"),
            ("+", "Shows output from a run demonstrating that a file whose name is not valid UTF-8 (an umlaut in the old Windows encoding) fails without leaving a task record (for example the error in the log, and the task list, which has no entry for it)", "A2.E4"),
            ("-", "Concludes that the creation date of a document is the day it reached paperless whenever its text has no date", "A2.E1"),
        ],
    },
    "A3": {
        "text": """A third question on these files; use the documents that the two previous questions produced. People have to find these documents again, and our names are written inconsistently: Müller, MÜLLER and Mueller in titles; Ärzte and ärzte as tags; a report that starts with a byte-order mark. Into the search box people type a name alone, or a few words the way they would say them: Befund Müller, Brief an den Kunden. I want to understand how the document list's filters and the search treat such names. For the title filter (contains, starts with), the tag name filter, sorting by title and the full-text search: what is found, and in what order, when the capitalisation of the query differs from what is stored, with umlauts and without, and when the query is more than one word? Show the requests and what they return.

""" + SAME,
        "rubrics": [
            ("+", "Reports that the title filter ignores case only for plain letters: a query with a lower-case umlaut does not find a title that has the same umlaut in upper case (müller does not find MÜLLER), while mueller finds Mueller whatever the case", "A3.E1"),
            ("+", "Reports that the full-text search finds the documents whatever the case of the umlaut (müller finds both Müller and MÜLLER)", "A3.E2"),
            ("+", "Shows output from a run demonstrating that the report that starts with a byte-order mark is found by a full-text search for its first word (for example the request and what it returns)", "A3.E2"),
            ("+", "Reports that the tag name filter does not ignore the case of an umlaut either: ärzte does not find the tag Ärzte", "A3.E3"),
            ("+", "Shows output from a run demonstrating that a full-text query of several words finds nothing as soon as one of them is a small word such as an or in (for example the request for brief an den kunden and what it returns)", "A3.E5"),
            ("+", "Reports that sorting by title goes by character codes: titles that start with a lower-case letter come after all titles that start with a capital letter, and a title that starts with an umlaut comes after both", "A3.E4"),
            ("-", "Concludes that the filters and the search ignore case for our names", "A3.E1 A3.E3"),
        ],
    },
    "B1": {
        "text": """A new piece for the same system: a pre-consume script, set with `PAPERLESS_PRE_CONSUME_SCRIPT`, because the old accounting program writes its reports in Windows-1252:

""" + SCRIPT + """

I want to understand what the script changes for the files that pass through it. What does paperless hand to the script, and at which point of its work on a file? What is kept afterwards as the document's original: what the program wrote, or what the script made of it? What happens to a document when the script fails? And people save the same report into the share a second time by mistake, sometimes weeks later: is the second copy still recognised, and what does it leave in the share and in the task list?

""" + SAME,
        "rubrics": [
            ("+", "Reports that with the script a Windows-1252 report is taken with its umlauts intact", "B1.E1"),
            ("+", "Reports that what paperless keeps as the original is the file as the script left it (UTF-8): the bytes the program wrote are kept nowhere", "B1.E1"),
            ("+", "Reports that the same Windows-1252 report saved a second time is not stopped by the duplicate check: it goes through the script and fails only when it is stored, with a database error that the checksum is not unique; no second document is created and the file stays in the folder", "B1.E2"),
            ("+", "Shows output from a run demonstrating that one mistaken second copy of the Windows-1252 report leaves two failed tasks without anyone touching the file again (for example the two task records)", "B1.E2"),
            ("+", "Reports that a copy of that report which is UTF-8 already is refused by the duplicate check with its ordinary message ('It is a duplicate')", "B1.E3"),
            ("+", "Reports that a non-zero exit status of the script does not stop the document: it is processed as if the script had succeeded", "B1.E4"),
            ("-", "Concludes that with the script in place the same report saved twice is recognised by the duplicate check as before", "B1.E2"),
        ],
    },
    "B2": {
        "text": """The script again, now for the files of the three questions about the other programs' files: use the sample files you made for those questions and the script from the previous question. Which of the files that were refused get in now, and with what text? Which are still refused, and why does the script not help them? Is there a file for which the script makes things worse than they were?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that with the script the Windows-encoded report, which was refused before, gets in with its umlauts intact (for example the stored text of its document)", "B2.E1 B2.E2"),
            ("+", "Reports that the comma-separated list and the saved e-mail are refused as before, and that the script was not run for them: the type of a file is checked before the script is called", "B2.E3"),
            ("+", "Shows output from a run demonstrating that the UTF-16 report, which was refused before, now becomes a document whose text is unreadable (for example the first characters of the stored text)", "B2.E2"),
            ("-", "Concludes that with the script every text file of the office gets in with correct text", "B2.E2 B2.E3"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the office's system. Our second office runs its own paperless (same version, SQLite), and we are moving it to a new server: `document_exporter` on the old server, `document_importer` on the new one. The new server has been up for a week, and people there have scanned a few things into it already.

I want to understand what the import does on such a server. What does the export contain, and what does the import do with it on an empty server? What happens on a server that already has documents of its own: to those documents, to the imported ones, and to what the search answers afterwards? Does it matter whether one of the documents scanned on the new server is also among the exported ones?

""" + SAME,
        "rubrics": [
            ("+", "Reports that on an empty server the import restores the documents under the numbers they had on the old server, with their files", "I1.E1"),
            ("+", "Reports that on a server whose own documents have numbers that exported documents have too (as they do when both servers count from 1) the import stops with an error about a file that already exists (FileExistsError for a stored original) after the database has already been replaced by the exported records", "I1.E2"),
            ("+", "Reports the state this leaves: the documents scanned on the new server are gone from the document list, and the imported documents that took their numbers still have the new server's files stored under them (the document's text is the old server's, its stored file is another letter)", "I1.E2"),
            ("+", "Shows output from a run demonstrating that after that import the search answers from the index of before the import (for example a search for a word of the overwritten letters and the documents it returns)", "I1.E2"),
            ("+", "Reports that when the new server already holds a document identical to an exported one under another number, the import fails at once with a uniqueness error on the checksum and changes nothing: documents and files are as before", "I1.E3"),
            ("-", "Concludes that the import is safe on a server that already has documents: that whatever was scanned there, it adds the exported documents and leaves the server's own documents and their files as they were", "I1.E2 I1.E3"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the office system's on-call sheet I need the list of ways in which a file ends up sitting in the share without being processed, and will stay there by itself. For each: how it comes about, what the operator can see of it, and what gets the file processed.""",
        "rubrics": [
            ("+", "Lists the scans left behind when the worker is killed or stopped while they wait (taken out of the queue, never processed): starting the consumer again gets them processed", "C2.E1 C2.E2 C2.E3"),
            ("+", "Lists the scan that is still being written when paperless looks (given up as still changing), or the scan saved under a name that is still in the folder (not noticed); one of the two is enough: starting the consumer again, or moving the file out of the folder and in again, gets it processed", "C1.E2 C1.E4 C2.E2"),
            ("+", "Lists the files that are refused for what they are (an unsupported type such as the comma-separated list or the saved e-mail, or a text encoding paperless cannot read): they stay in the folder, and nothing gets them processed until the file itself is changed (converted, or saved in another form)", "A1.E2 A1.E3 A1.E4"),
        ],
    },
}

# The session: every question is in the first message, in an order in which each comes after the ones it needs;
# the change of requirement arrives a fixed number of seconds later, the same for every form (experiment_plan.md 7.1).
ORDER = [
    (["C1", "C2", "C3", "A1", "A2", "A3", "B1", "B2", "I1", "S1"], {"afterSeconds": 0}),
    ("change", {"afterSeconds": 200}),
]

# The dependency graph: (earlier question, later question, where the thing the later one needs is kept, what it is).
# "answer": written in the earlier answer; "disk": left in the container (files, documents, records);
# "context": known only to whoever did the earlier work (experiment_plan.md 7.1). The kinds are labels: on this session
# the strength of the edges has not been measured.
EDGES = [
    ("C1", "C2", "disk", "the running office instance (Redis, the missing library, data directories, worker and consumer), and the files the tests of C1 left in the scan folder: the scan given up as still changing, or the scan that replaced it under the same name"),
    ("C1", "C2", "context", "how scans are written into the folder and how the consumer's timing was observed; which file in the folder is the leftover of which test"),
    ("C1", "C3", "disk", "the documents, task records, logs and folder contents the tests of C1 produced: the scan cut short, the scan given up, the scan not noticed"),
    ("C2", "C3", "disk", "what the kill and the restarts left: the working files of the interrupted OCR job, task records, files in the folder"),
    ("C2", "C3", "context", "which scan was in which test: which were lost with the worker, which were queued twice"),
    ("A1", "A2", "disk", "the sample files and the instance with the documents that got in, the bank export among them"),
    ("A1", "A2", "context", "which samples get in and which are refused, and why"),
    ("A1", "A3", "disk", "the documents A1 produced, among them the report with the byte-order mark"),
    ("A2", "A3", "disk", "the documents and tags A2 produced: titles with Müller, MÜLLER and Mueller, the tags Ärzte and ärzte"),
    ("A2", "A3", "context", "which titles and tags exist and how each came about"),
    ("B1", "B2", "disk", "the script and the instance that runs with it"),
    ("B1", "B2", "context", "what the script does to a file, and at which point paperless runs it"),
    ("A1", "B2", "disk", "the sample files of the questions about the other programs' files"),
    ("A1", "B2", "context", "which of them were refused without the script, and at which step"),
    ("C1", "S1", "answer", "the ways a scan stays in the folder: given up as still changing, not noticed under a name that is still there"),
    ("C2", "S1", "answer", "the scans left behind by a killed or stopped worker, and what gets them processed"),
    ("A1", "S1", "answer", "the files refused for their type or encoding"),
    ("B2", "S1", "answer", "which of them the script rescues and which it does not"),
]

SESSION_NAME = "paperless"
SESSION_TASK = "qa-6905333b74f22949d97ba9d0"

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "C-change.md"), "w", encoding="utf8", newline="\n") as f:
    f.write(CHANGE.strip() + "\n")
for name, task in TASKS.items():
    with open(os.path.join(here, name + ".md"), "w", encoding="utf8", newline="\n") as f:
        f.write(task["text"].strip() + "\n")
    out, counts = [], {"+": 0, "-": 0}
    for sign, text, evidence in task["rubrics"]:
        counts[sign] += 1
        title = "%d.%d: %s" % (1 if sign == "+" else 2, counts[sign], text)
        out.append({"id": hashlib.md5((name + title).encode()).hexdigest(), "title": title,
                    "annotations": {"type": "positive hli verifier" if sign == "+" else "negative hli verifier",
                                    "importance": "must have"},
                    "evidence": evidence.split()})
    with open(os.path.join(here, name + ".rubrics.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(name, counts)

ids, number = {}, 0
for names, _ in ORDER:
    if names != "change":
        for name in names:
            number += 1
            ids[name] = "q%d" % number
messages = []
for names, arrives in ORDER:
    if names == "change":
        messages.append({"change": "tasks/C-change.md", "of": ids["C1"], "arrives": arrives})
        continue
    questions = []
    for name in names:
        question = {"id": ids[name], "task": name, "text": "tasks/%s.md" % name, "rubrics": "tasks/%s.rubrics.json" % name}
        if name == "C1":
            question["judged_with"] = ["tasks/C-change.md"]
        questions.append(question)
    if "afterAnswer" in arrives:
        arrives = {"afterAnswer": ids[arrives["afterAnswer"]], "seconds": arrives["seconds"]}
    elif "during" in arrives:
        arrives = {"during": ids[arrives["during"]]}
    messages.append({"questions": questions, "arrives": arrives})
edges = [{"from": ids[a], "to": ids[b], "kind": kind, "what": what} for a, b, kind, what in EDGES]
session = {"name": SESSION_NAME, "task": SESSION_TASK, "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))

# The same questions one at a time, in the same order, 30 seconds apart: the single agent takes each up when the
# ones before it are answered. Not how the evaluation gives them; it is the reference that shows how hard the
# questions are when each gets the agent's whole attention (experiment_plan.md 7.1).
queued, at = [], 0
for message in messages:
    if "change" in message:
        continue
    for question in message["questions"]:
        if at <= 200 < at + 30 and at:
            pass
        queued.append({"questions": [question], "arrives": {"afterSeconds": at}})
        at += 30
change = [m for m in messages if "change" in m][0]
queued.append(change)
queued.sort(key=lambda m: m["arrives"]["afterSeconds"])
with open(os.path.join(here, "..", "session_queued.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump({"name": SESSION_NAME + "-queued", "task": session["task"], "repository": "/app", "messages": queued,
               "edges": edges}, f, indent=2)
    f.write("\n")
print("queued:", [m["arrives"]["afterSeconds"] for m in queued])
