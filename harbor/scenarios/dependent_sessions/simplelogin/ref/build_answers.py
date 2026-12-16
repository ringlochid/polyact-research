#!/usr/bin/env python3
"""Writes the reference answers of the simple-login session: answers/out/<question id>.txt, as an agent would hand
them in.

A reference answer is the reasoning in answers/<task>.md (how each finding was reached) followed by the raw output
of the reference script for that task (out/run1/<task>.txt), where the task has one. The judge must rate every
reference answer right, and an answer that found nothing wrong (answers/empty/) wrong (experiment_plan.md 7.1).

    python build_answers.py
"""

import json
import os

here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(here, "answers", "out"), exist_ok=True)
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
        print("%s (%s): %d bytes" % (question["id"], task, len(answer)))
