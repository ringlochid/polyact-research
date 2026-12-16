#!/usr/bin/env python3
"""Writes the reference answers of the sftpgo session: answers/out/<question id>.txt, as an agent would hand
them in, and answers/empty/<question id>.txt, the answer of somebody who found nothing.

A reference answer is the reasoning in answers/<task>.md (how each finding was reached) followed by the raw output
of the reference script for that task (out/run1/<task>.txt), where the task has one. The judge must rate every
reference answer right, and every empty answer wrong (experiment_plan.md 7.1).

    python build_answers.py
"""

import json
import os

EMPTY = ("I set this up in the container and ran SFTPGo as described. In my tests everything behaved as "
         "documented: users were created and changed through the REST API and could log in, uploads landed in "
         "the users' home directories, dumps were saved and loaded, the database scripts applied cleanly, and "
         "portable mode served its directory. I found no case in which SFTPGo does something other than what is "
         "expected, and I see no problem with the setup.")

here = os.path.dirname(os.path.abspath(__file__))
for folder in ("out", "empty"):
    os.makedirs(os.path.join(here, "answers", folder), exist_ok=True)
with open(os.path.join(here, "..", "session.json"), encoding="utf8") as f:
    session = json.load(f)
for message in session["messages"]:
    for question in message.get("questions", []):
        task = question["task"]
        with open(os.path.join(here, "answers", task + ".md"), encoding="utf8") as f:
            answer = f.read().strip()
        raw = os.path.join(here, "out", "run1", task.lower() + ".txt")
        if os.path.exists(raw):
            with open(raw, encoding="utf8") as f:
                evidence = f.read().strip()
            answer = "\n\n".join([answer, "Raw output of the reproduction (sections E1, E2, ... are cited above):", evidence])
        with open(os.path.join(here, "answers", "out", question["id"] + ".txt"), "w", encoding="utf8", newline="\n") as f:
            f.write("<<FINAL_ANSWER>>\n" + answer + "\n<<FINAL_ANSWER>>\n")
        with open(os.path.join(here, "answers", "empty", question["id"] + ".txt"), "w", encoding="utf8", newline="\n") as f:
            f.write("<<FINAL_ANSWER>>\n" + EMPTY + "\n<<FINAL_ANSWER>>\n")
        print("%s (%s): %d bytes" % (question["id"], task, len(answer)))
