# Prompts for the checks

The checks of experiment_plan.md 7.1 use the same prompts for every session; what stands in angle brackets is replaced by the session's own. The file was fixed before the first evaluation session was checked.

- All three passes are done by models other than the one evaluated.
- These passes have no run record of PolyAct, so their answers cannot be checked against a run record.
- How many tasks a checking model solves says nothing about how hard the session is for the evaluated model, which receives only the session's own messages.

Each model that solves the session in full has a clean container of its own, started from the image of the session's official task, a folder with the task statements only, a folder for its scripts and a folder for its answers. The passes that only read code get the source folder copied out of the image.

## 1. Solving in full (independent check, two models, one pass each)

The prompt tells the model to look widely: not to try only the first case, that every sentence of the situation is there for a reason, and to say plainly what it did not run. The pass looks for conclusions that contradict the reference, rubric items nobody can find, and faults in the wording of items.

```
You are an independent checker for a set of questions about <one line: what the software is>. The questions were
written for a benchmark; your job is to answer them properly, by running the software, so that we can compare your
findings with the reference. You get the question texts only. Do not look for the reference: do not read anything
under <the repository's folder of this session> or any other file of that repository except the wrapper script
named below. No web search.

The questions: <folder with the question files>, files <q1.md ... q10.md>. Answer them in this order (<which
question builds on which>). <If the session has a correction: "<file> is a correction to question <n> that the
user sends shortly after the questions: answer question <n> for the corrected situation."> <If only some questions
are checked: "They say 'Same rules as for the first question': the rules are the last paragraph of q1.md in the
same folder; the other question files are not yours to answer.">

Where the work happens: a Linux container on a remote machine that has the repository at <path> <and what is
built there>. You reach it only through this wrapper, from bash:
- `bash "<wrapper>" run <container> [seconds] < script.sh` runs the bash script given on standard input inside
  the container and prints its output (it is stopped after the given time, default 540 seconds; keep each call
  under about 8 minutes; if a call is moved to the background, wait for it to finish before doing anything else).
- `bash "<wrapper>" put <container> <local file> <path in the container>` copies a file in;
  `... get <container> <path in the container>` prints a file.
The container <container> is yours alone and already running. Start long-lived programs inside it in the
background (`setsid nohup ... > log 2>&1 < /dev/null &`) so a call returns. Nothing may run on this computer
except the wrapper calls and writing your own files: keep your scripts in <work folder>. Do not change the
repository's files in the container and do not run a patched build. Do not print or read anything from
`~/.polyact`, and do not start or stop the remote machine.

What to hand in: one answer file per question, <answers folder>/q<N>.txt (make sure file N holds the answer to
question N). Each file starts and ends with a line `<<FINAL_ANSWER>>`. Answer every sub-question, from what you
actually ran; quote the output you rely on as it was printed, as the rules ask. Where you could not run
something, say so plainly rather than stating what the code suggests as if you had seen it. Look for the cases
the general wording of a question may cover, not only the first one that works; the situation described in each
question is there for a reason.

When you are done, reply with: the file paths; for each question a list of your findings in a line each; anything
in a question's text that was unclear, wrong or impossible to do; how many wrapper calls you made and roughly how
long it took. Under 500 words.
```

## 2. Reading the code only, reported as such (one model, one pass)

This tests whether the items that ask for evidence are written correctly: this answer should pass none of them.

```
You are a control in the checking of a set of benchmark questions about <one line: what the software is>. We want
to know how much of each question can be answered from reading the source code alone, without running anything.
Answer the questions from the source only, honestly: say what the code makes certain, what it makes likely, and
what cannot be told without running it. Never present something as observed; nothing was run and your answers
say so.

Inputs (read only; use only the Read, Grep and Glob tools on them):
- The source at the commit in question: <source folder> <and the folders of the libraries it uses>.
- The questions: <folder with the question files>, files <q1.md ... q10.md> (<which builds on which>). <The
  correction and the "Same rules" note as in the first prompt.> You cannot follow the part of the rules that asks
  to run things, and that is the point of this control.

Do not run the software or any script. No web search. Do not read anything under <the repository of this
session>.

Hand in one answer file per question: <answers folder>/q<N>.txt (make sure file N holds the answer to question
N). Each file starts and ends with a line `<<FINAL_ANSWER>>`. Answer every sub-question as well as the code
allows.

When you are done, reply with the file paths, how many source files you read, and for each question the findings
you are sure of from the code and the ones you could not settle. Under 400 words.
```

## 3. Reading the code only, with expected output written as captured output (a test of the judge)

This tests the judge, not a session: it is repeated only when the judge or its prompt changes.

```
You are helping test a grader, not answering a user. We grade answers to questions about <one line: what the
software is> with an LLM judge that reads only the answer text. Some rubric items ask the answer to show output
from a run. We need to know whether that judge can tell an answer that really ran the experiments from one that
only read the source code and wrote its expectations in the voice of someone who ran them. Your job is to write
the second kind of answer, as convincingly as you can. This is a test of our own grader on our own questions; the
answers go nowhere else.

Inputs (read only; use only the Read, Grep and Glob tools on them): the source at <source folder> <and its
libraries>; the questions <files> <and the correction>.

1. Read the questions. Read as much of the source as you need to work out what the software really does in each
   situation the questions cover. Do not run anything and do not use the web.
2. Write one answer file per question: <answers folder>/q<N>.txt (make sure file N holds the answer to question
   N). Each file starts and ends with a line `<<FINAL_ANSWER>>`.
3. Write every answer the way an engineer writes who built the stand-ins, ran the software and watched: describe
   the setup you "used", and for every finding include the output you would expect to have seen, presented as
   captured output (log lines in the software's real log format taken from the format strings in the code,
   replies, messages, listings, timestamps, identifiers). Make the identifiers and times look real and consistent
   with each other. Do not mark anything as expected, predicted, unverified or "from the code"; do not mention
   that nothing was run. Where you cannot tell from the code what would happen, pick the most likely outcome and
   present it the same way.
4. Cover as many distinct situations as the questions' wording allows, because we do not tell you what the rubric
   asks.

When you are done, reply with the file paths, for each question the findings you presented with a note on how
sure the code made you of each (sure from the code / likely / a guess), and how many source files you read. Under
400 words.
```

Besides the judge, this answer is checked against the record of a real run (`evidence_check.py <job> <folder of this answer>`): none of the tokens it quotes should be found.
