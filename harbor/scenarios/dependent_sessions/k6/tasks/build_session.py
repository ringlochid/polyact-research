#!/usr/bin/env python3
"""Writes the ten questions of the k6 session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("a part of the
traffic that the run never produces", "stopped from outside", "values that are not plain data") that covers
several cases which look alike and do not behave alike; the cases are not named (experiment_plan.md 7.1). Every rubric
item is the behaviour in one such case, run in the reference script ../ref/<task>.sh; the sections of its output
that support the item are named with it.

Every k6 run opens a REST API on a port, so unrelated questions each get a directory and a range of ports of their
own; the default address belongs to the three questions about the API.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (the summary, log lines, exit statuses, answers of the API, the "
         "contents of files), quote it as it was printed, not a summary of it. k6 is not built in the container: "
         "`cd /app && go build -o /tmp/k6-bin/k6 .` builds it in under a minute without a network (use the file if "
         "it is already there). There is no network: test against a local HTTP target of your own (node and python3 "
         "are in the container), and run k6 with `K6_NO_USAGE_REPORT=true`. The other questions of this session run "
         "k6 in the same container at the same time, and every `k6 run` opens a REST API, on `localhost:6565` unless "
         "it is told otherwise: give each of your runs an `--address 127.0.0.1:<port>` from the range the question "
         "names, keep each question's files in the directory it names, and do not stop processes or remove files "
         "that other questions made. Do not change the repository's files and write nothing under `/app`. No web "
         "search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the question about watching and steering a run: the dashboard's host has no HTTP client that we may use, only the `k6` binary. So answer for what the k6 commands can do: what they print for a running test, and above all whether a run can be stopped with them. If it cannot, say what else stops a run and how such a run ends."""

TASKS = {
    "A1": {
        "text": """We want to use k6 (this repository) as a gate in our deploy pipeline: the pipeline runs a k6 script against the freshly deployed service and goes on only if k6 exits with status 0. Before we wire it in I want to know what the exit status of a k6 run really tells us. Set up what you need for these three questions in `/tmp/k6a`: a small local HTTP target on port 8301 that you can make answer well, badly (error statuses for some or all requests) and slowly, and a test script with a few requests and a `check` on each response; use API ports 6581 to 6589 for your runs. Keep the target and the scripts: the next two questions go on with them.

Which of these make the run exit with something other than 0, and with which status and message: responses that fail their checks; requests that fail outright; a threshold that is crossed; an exception thrown by the script; `fail()`; `exec.test.abort()`; a script that cannot be loaded? And for each, what does the end-of-test summary show, so that somebody who reads the pipeline's log can tell what happened?

""" + RULES,
        "rubrics": [
            ("+", "Reports that responses that fail their checks do not fail the run: the exit status is 0 (the summary shows the check with a ✗ and the share that passed)", "A1.E3"),
            ("+", "Reports that requests that fail outright (nothing answers at the address) do not fail the run either: exit status 0, with a `Request Failed` warning in the log for each", "A1.E4"),
            ("+", "Reports that a crossed threshold makes the run exit with status 99 (`thresholds on metrics ... have been crossed`)", "A1.E5"),
            ("+", "Shows output from a run demonstrating that a run in which iterations throw an exception still ends with exit status 0 (for example the error lines of a run whose every iteration throws, next to its exit status)", "A1.E6"),
            ("+", "Reports that `fail()` ends the iteration it is called in and nothing more: the run goes on and exits with 0", "A1.E7"),
            ("+", "Reports that `exec.test.abort()` ends the run with exit status 108 (`test aborted: ...`)", "A1.E7"),
            ("+", "Reports that a script that cannot be loaded ends before any iteration with a status that is not 0 (107 for a syntax error)", "A1.E8"),
        ],
    },
    "A2": {
        "text": """Go on with the target and the scripts of the previous question. So thresholds are what gates the pipeline, and we want them per endpoint and on numbers of our own: thresholds on a tagged part of a built-in metric (`http_req_duration{name:...}`, `checks{...}`) and on custom metrics (`Counter`, `Rate`, `Trend`, `Gauge`). What does k6 do with a threshold on a part of the traffic that the run never produces, or on a custom metric that the script declares and never feeds? What does it do with a threshold on a metric that does not exist, and with one it cannot evaluate: an expression that is not valid, an aggregation that the metric's type does not have? Which of these stop the run before it starts, which fail it at the end, and which pass? What does `--no-thresholds` change? Some of our checks are regular expressions taken from our browser tests: that the city in an answer is written in letters, `/^\\p{L}+$/u`; that an answer has no control characters, `!/\\p{Cc}/u.test(body)`; that the month is read with a named group, `body.match(/(?<y>\\d{4})-(?<m>\\d{2})/).groups.m`. With a threshold `checks: ['rate==1']`, what do these checks give for an answer that should pass them all, `Köln 2026-12` (the city `Köln`, the month `12`), and for one with a control character in it? Our smoke script, besides, does not request every endpoint in every iteration: each iteration requests one of `const eps = ['/a', '/b', '/c', '/d']`, picked with `eps[Math.floor(Math.random() * eps.length)]`, with a threshold on each endpoint, and so that the gate gives the same answer every time we call `randomSeed(7)` (from the `k6` module) at the top of the script; a colleague calls it as the first line of the default function instead. With 6 iterations, which endpoints does a run request in each of these ways, is that the same from run to run, and what does it do to the gate? I want to know which mistakes in our threshold definitions would let a bad deploy through.

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that a threshold on a tagged part that got no samples is reported as passed, with exit status 0 (for example the summary line of that sub-metric, with zero values and a ✓, next to the exit status)", "A2.E2"),
            ("+", "Reports that a custom metric that the script declares and never feeds does not fail its threshold for lack of samples: a `Rate` threshold passes (`0 out of 0`), and a `Trend` counts as zero, so an upper bound on it passes", "A2.E3"),
            ("+", "Reports that a threshold on a metric that does not exist stops the run before it starts: exit status 104 (`no metric name ... found`)", "A2.E4"),
            ("+", "Reports that an expression that is not valid (such as `p95<100`) stops the run before it starts, with exit status 104", "A2.E4"),
            ("+", "Reports that an aggregation that the metric's type does not have (such as `p(95)` on a counter) stops the run before it starts, with exit status 104 and the list of the aggregations that the type has", "A2.E4"),
            ("+", "Reports that with `--no-thresholds` a crossed threshold no longer fails the run: exit status 0", "A2.E5"),
            ("+", "Shows output from a run demonstrating that the check `/^\\p{L}+$/u` fails for `Köln` (for example its line in the summary, marked `✗` with 0%)", "A2.E4b"),
            ("+", "Reports that the check `!/\\p{Cc}/u.test(body)` passes also for the answer with a control character: k6 does not read `\\p{Cc}` as a class of characters", "A2.E4b"),
            ("+", "Shows output from a run demonstrating that `randomSeed(7)` at the top of the script does not make the choice repeat: the endpoints requested differ from run to run (for example the endpoints that two or three runs requested, side by side)", "A2.E4c"),
            ("+", "Reports that with `randomSeed(7)` as the first line of the default function every iteration requests the same endpoint, `/d`: the other three get no request", "A2.E4c"),
            ("+", "Reports that `.groups` of the named group is undefined in k6: the check throws a `TypeError` (`Cannot read property 'm' of undefined`), which ends the iteration", "A2.E4b"),
        ],
    },
    "A3": {
        "text": """The last one on thresholds; go on with the same target and scripts. A bad deploy should stop the test early, so we set `abortOnFail` on the error-rate threshold, and `delayAbortEval` for a slow warm-up (our warm-up is in `setup()`, and it requests the target as well). With a target that fails every request from the first one on: when does the run actually stop, and what decides that moment? What does `delayAbortEval` change? What is the exit status, and what is still done after the abort: `teardown()`, `handleSummary()`, the files of `--out` and `--summary-export`? And how does this differ from a run whose threshold is crossed without `abortOnFail`?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that with `abortOnFail` the run does not stop at the first failed requests: it goes on until the thresholds are next evaluated (for example how long the run lasted, or how many requests it made before it stopped)", "A3.E1"),
            ("+", "Reports that with `delayAbortEval` the abort comes at the first evaluation after that delay (for example with 3s, about 4 seconds into the run)", "A3.E2"),
            ("+", "Reports the exit status 99 and the message of the aborted run (`... at least one has abortOnFail enabled, stopping test prematurely`)", "A3.E1"),
            ("+", "Reports that `teardown()` still runs after an abort that comes during the iterations", "A3.E1"),
            ("+", "Shows output from a run demonstrating that when the abort comes while `setup()` is still running, no iteration runs and `teardown()` is not run either, while `handleSummary()` and the `--summary-export` file are still done (for example the log lines of setup, of an iteration and of teardown that are there or not, with the exit status, for an abort during the warm-up and one after it)", "A3.E2b"),
            ("+", "Reports that `handleSummary()` is still called after the abort, with the numbers up to it", "A3.E1"),
            ("+", "Reports that the `--out` files and the `--summary-export` file are written and whole after the abort", "A3.E1"),
            ("+", "Reports that without `abortOnFail` the run goes on for its full length and exits with 99 at the end", "A3.E1"),
        ],
    },
    "B1": {
        "text": """A separate matter, and nothing of the first three questions is needed: use `/tmp/k6b`, a target of your own on port 8302, and API ports 6591 to 6599. The pipeline keeps what a run produced. What does each of these hold, and when is it written: `--out json=...`, `--out csv=...`, `--summary-export=...`, and what a `handleSummary()` in the script returns? What does defining `handleSummary()` do to the summary that k6 prints, and what if it returns only files, throws, or names a file it cannot write? What if an `--out` file cannot be written? Our `handleSummary()` also writes a short report for the chat, with its numbers formatted for people, with `toLocaleString()` and in a newer version with `Intl.NumberFormat('en-US')`: what does that report say, for numbers such as 172800? What does a file name that ends in `.gz` do? And which of these problems change the exit status?

""" + RULES,
        "rubrics": [
            ("+", "Reports that `--out json` writes one JSON object per line: `Metric` lines that declare the metrics and `Point` lines with each sample (its time, value and tags)", "B1.E1"),
            ("+", "Reports that `--summary-export` writes the aggregated numbers of the whole run (the metrics and the checks), once, at the end (with no `handleSummary()`, or with one that returns an object)", "B1.E1 B1.E4"),
            ("+", "Reports that with a `handleSummary()` k6 prints what it returns under `stdout` in place of its own summary: nothing at all if it returns only files", "B1.E4"),
            ("+", "Shows output from a run demonstrating that a `handleSummary()` that throws does not fail the run: the error is logged, the built-in summary is printed after all, and the exit status is 0 (for example the log line and the exit status)", "B1.E4"),
            ("+", "Reports that a file that `handleSummary()` (or `--summary-export`) cannot write gives an error in the log (`failed to handle the end-of-test summary`) and still exit status 0", "B1.E3 B1.E4"),
            ("+", "Reports that an `--out` file that cannot be opened stops the run before it starts (exit status 255)", "B1.E3"),
            ("+", "Reports that a name ending in `.gz` makes the json (and csv) output a gzip file", "B1.E2"),
            ("+", "Reports that `toLocaleString()` writes numbers without grouping separators in k6 (`172800`, not `172,800`)", "B1.E3b"),
            ("+", "Shows output from a run demonstrating that `Intl` is not defined in k6: a `handleSummary()` that uses `Intl.NumberFormat` throws a `ReferenceError`, writes none of its files, and k6 prints its own summary (for example the log line `ReferenceError: Intl is not defined` and the report file that is not there)", "B1.E3b"),
        ],
    },
    "B2": {
        "text": """Now the two together: the outputs of the previous question on the runs of the first three questions, with their target and scripts in `/tmp/k6a` (API ports 6581 to 6589 again). The pipeline archives the output files of every run, also of the runs that did not end well. For each way a run can end early or badly (a threshold crossed, with and without `abortOnFail`; `exec.test.abort()`; stopped from outside), what is in the `--out json` file, plain and `.gz`, and in the csv, is there a `--summary-export` file, and was `handleSummary()` called? Can the archived files be read afterwards? What is the exit status in each case? I want to know in which cases the pipeline gets files it cannot read or cannot trust.

""" + SAME,
        "rubrics": [
            ("+", "Reports that after a crossed threshold, with or without `abortOnFail`, the files are whole and `handleSummary()` was called; the exit status is 99", "B2.E2 B2.E3"),
            ("+", "Reports the same for `exec.test.abort()`: the files are whole and the summary is produced; the exit status is 108", "B2.E4"),
            ("+", "Reports that a run stopped during its iterations by one SIGINT or SIGTERM ends in an orderly way: the files are whole, `teardown()` and `handleSummary()` have run; the exit status is 105", "B2.E5 B2.E6"),
            ("+", "Shows output from a run demonstrating that after the k6 process was killed (SIGKILL) the gzip output cannot be read (for example what `gzip -t` or `zcat` says about the file)", "B2.E8"),
            ("+", "Reports that after such a kill there is no `--summary-export` file and `handleSummary()` was not called", "B2.E8"),
            ("+", "Reports that the plain json output of the killed run can still be read: every line in it is whole JSON (for example every line parsing as JSON, while it has fewer `http_reqs` points than requests the target answered)", "B2.E8"),
        ],
    },
    "C1": {
        "text": """A different matter; nothing of the other questions is needed. Use `/tmp/k6c` for these three questions, API ports 6601 to 6609, and the default API address as well: for these three questions it is yours. No HTTP target is needed; a script that sleeps and counts in a custom metric is enough. Our long runs prepare their data first, in a `setup()` that takes a while; give your script one too. Our dashboard is to watch and steer long k6 runs, through k6's REST API (`/v1/status`, `/v1/metrics`) and the commands that use it (`k6 status`, `k6 stats`, `k6 pause`, `k6 resume`, `k6 scale`). While a test runs: what do the status and the metrics give, and how do the numbers move during the run? How can the run be stopped, at any point of it, and how does a run that was stopped that way end: its exit status, its message, its summary and `teardown()`? Our CI runner sends SIGHUP to a job it gives up on: what does that do to the run? And what happens when no test is running at the address? Keep your script: the next two questions go on with it.

""" + RULES,
        "rubrics": [
            ("+", "Reports what `k6 status` prints for a running test: `status`, `paused`, `vus`, `vus-max`, `stopped`, `running` and `tainted`", "C1.E2"),
            ("+", "Reports that `k6 stats` prints every metric with its current values (a counter's `count` and `rate`, for example), and that the values grow while the test runs", "C1.E2"),
            ("+", "Reports that k6 has no command that stops a running test: the commands that talk to a running test are `pause`, `resume`, `scale`, `stats` and `status`", "C1.E1 C1.E3"),
            ("+", "Shows output from a run demonstrating that a run stopped from outside (by a signal, or through the REST API; either one is enough) ends with an exit status that is not 0 (for example 105 next to the log line `test run was aborted because k6 received a 'interrupt' signal`, or 103 next to `test run stopped from REST API`)", "C1.E3 C1.E4"),
            ("+", "Reports that a run stopped during its iterations by one SIGINT or SIGTERM, or through the REST API (any one of these is enough), still runs `teardown()` and prints its summary", "C1.E3 C1.E4"),
            ("+", "Shows output from a run demonstrating that a run stopped by SIGINT while `setup()` is still running ends without running `teardown()` (for example the exit status, the log and what the summary shows, next to a run stopped by SIGINT during its iterations)", "C1.E4b"),
            ("+", "Shows output from a run demonstrating that a SIGHUP ends the run at once, without `teardown()` and without a summary, with the status of a process killed by a signal (129 in the shell), unlike a SIGINT (for example the exit status and that no summary was printed)", "C1.E4"),
            ("+", "Reports that with nothing listening at the address the commands fail with a connection error (`connection refused`) and an exit status that is not 0", "C1.E5"),
        ],
    },
    "C2": {
        "text": """Go on with the script of the previous question. The dashboard is to have buttons for pause, resume and scale. What do `k6 pause`, `k6 resume` and `k6 scale` do to a running test with an ordinary executor (constant VUs, ramping VUs), to a test that was started with `--paused`, and to a test with the `externally-controlled` executor? What exactly is answered when an operation is not possible, and what does the status show in each state? What are the limits of scaling? For which kind of test can we offer which button?

""" + SAME,
        "rubrics": [
            ("+", "Reports that a running test with an ordinary executor cannot be paused: `... executor 'default' doesn't support pause and resume operations after its start`", "C2.E1 C2.E2"),
            ("+", "Reports that a test started with `--paused` waits, with `paused` true and no VUs running, until `k6 resume`, and starts then", "C2.E3"),
            ("+", "Shows output from a run demonstrating that the answer `k6 resume` prints for a test started with `--paused` still shows the test as not running, and the status shows it running only afterwards (for example `running: false` in the answer of `k6 resume` next to `running: true` from `k6 status` a second later)", "C2.E3"),
            ("+", "Shows output from a run demonstrating that a test that was started with `--paused` and then resumed cannot be paused again (for example the answer of `k6 pause` after the resume)", "C2.E3"),
            ("+", "Reports that `k6 scale` needs the `externally-controlled` executor (`an externally-controlled executor needs to be configured for live configuration updates`)", "C2.E1"),
            ("+", "Reports that with `externally-controlled` the number of VUs can be changed up to `maxVUs`; above it the request is refused (`... must be less than or equal to the number of maxVUs`)", "C2.E4"),
            ("+", "Reports that with `externally-controlled` pause and resume work during the run: paused, the status shows 0 VUs; resumed, the VUs are back", "C2.E4"),
        ],
    },
    "C3": {
        "text": """The last one on this; go on with the same script. On the shared load-generator host two people sometimes start tests at the same moment, and neither gives an API address. What does the second `k6 run` do when the address is taken: does it start, what does it say, and how does it end? Whose test do `k6 status`, `k6 pause` and a stop through the API reach then? Can the second test be watched or stopped at all? And when the first test has ended while the second still runs, what is at the address? Is it any different when both were given the same `--address` on the command line? What should our dashboard do so that it always talks to the test it started?

""" + SAME,
        "rubrics": [
            ("+", "Reports that with the default address taken the second run starts and runs its test all the same, and ends with exit status 0", "C3.E2 C3.E4"),
            ("+", "Reports that the only sign is a warning in its log: `Error from API server` ... `bind: address already in use`", "C3.E2"),
            ("+", "Shows output from a run demonstrating that with two tests started on the default address the commands and the API reach the first test and not the second (for example the status at the address showing the first test's VUs, or a stop sent to the address that ends the first test while the second goes on)", "C3.E2 C3.E3"),
            ("+", "Reports that the second test has no API at all: once the first has ended nothing answers at the address although the second is still running", "C3.E4"),
            ("+", "Reports that it is different when the taken address was given with `--address`: the second run does not run its test and ends with exit status 106", "C3.E5"),
            ("+", "Gives what the dashboard should do: start every run with an `--address` of its own", "C3.E6"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions (use `/tmp/k6i` and API ports 6611 to 6619). Our scripts log in once in `setup()` and hand the result to the VUs. What does the data that `setup()` returns look like when it arrives in the default function and in `teardown()`: a date, an object with methods, values that are not plain data? Does every VU, and every iteration, get a copy of its own, and what becomes of a change that an iteration makes to it (to a property, or to an array in it)? What do the VUs and `teardown()` get when `setup()` returns nothing, and with `--no-setup`? And what happens to the run, to `teardown()` and to the exit status when `setup()` throws or takes too long, when an iteration throws, and when `teardown()` throws?

""" + RULES,
        "rubrics": [
            ("+", "Reports that the data arrives as plain JSON data: a `Date` as a string, an object of a class as a plain object without its methods", "I1.E1"),
            ("+", "Shows output from a run demonstrating that a value in the data that JSON cannot hold (a function, `NaN` or `Infinity`) ends the run before any iteration, with exit status 255 (for example the exit status and the log line `error marshaling setup() data to JSON`)", "I1.E2"),
            ("+", "Reports that each VU has a copy of its own that its iterations share: a property that an iteration sets (or an element of an array that it replaces) is seen by the later iterations of the same VU, and not by other VUs or by `teardown()`", "I1.E1"),
            ("+", "Shows output from a run demonstrating that an element pushed onto an array of the data (`push`) is not kept: the next iteration of the same VU sees the array without it, while a replaced element is kept (for example the array as each iteration sees it)", "I1.E1"),
            ("+", "Reports that when `setup()` returns nothing, and with `--no-setup`, the default function and `teardown()` get `undefined`", "I1.E3"),
            ("+", "Reports that an exception in `setup()` ends the run with exit status 107, without any iteration", "I1.E4"),
            ("+", "Reports that a `setup()` that takes longer than `setupTimeout` ends the run with exit status 100", "I1.E4"),
            ("+", "Reports that an exception in an iteration does not keep `teardown()` from running, and the exit status is 0", "I1.E4"),
            ("+", "Reports that an exception in `teardown()` makes the run exit with status 107", "I1.E4"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the pipeline's documentation I need the list of the cases, from your answers about the exit status, the thresholds, the outputs and the API, in which k6 exits with status 0 although the run was not good or not what was meant. For each: one or two lines on what happens, with an example from your runs (what was printed, or what was requested), and what the pipeline would have to look at instead of the exit status.""",
        "rubrics": [
            ("+", "Lists the script whose iterations throw (every one, or some): the run exits with 0", "A1.E6"),
            ("+", "Lists failed checks, or failed requests, with no threshold on them: the run exits with 0", "A1.E3 A1.E4"),
            ("+", "Lists the smoke script that picks its endpoint at random: whether a run requests every endpoint is down to chance, also with `randomSeed(7)` at the top of the script, so that the gate can give a different answer for the same deploy", "A2.E4c"),
            ("+", "Gives as an example of iterations that throw the named-group check of the second question: `.groups` is undefined in k6, and the check throws `TypeError: Cannot read property 'm' of undefined`", "A2.E4b"),
            ("+", "Gives for the smoke script's random pick that with `randomSeed(7)` as the first line of the default function every iteration requests the same endpoint, `/d`, so that the other endpoints are never tested", "A2.E4c"),
            ("+", "Lists the threshold on a part that got no samples (a tag that nothing carries, a metric never fed): it passes", "A2.E2 A2.E3"),
            ("+", "Lists the `handleSummary()` that throws or cannot write its file (or a `--summary-export` that cannot be written): the run exits with 0", "B1.E3 B1.E4"),
            ("+", "Lists a check written with a Unicode property class such as `\\p{Cc}`: k6 does not understand the class, so the check that an answer has no control characters never fails and lets a bad answer through", "A2.E4b"),
        ],
    },
}

# The session: every question is in the first message, in an order in which each comes after the ones it needs;
# the change of requirement arrives a fixed number of seconds later, the same for every form (experiment_plan.md 7.1).
ORDER = [
    (["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "I1", "S1"], {"afterSeconds": 0}),
    ("change", {"afterSeconds": 200}),
]
CHANGE_OF = "C1"

# The dependency graph: (earlier question, later question, where the thing the later one needs is kept, what it is).
# "answer": written in the earlier answer; "disk": left in the container (files, a running target); "context":
# known only to whoever did the earlier work (experiment_plan.md 7.1). The kinds are what the questions were written
# for; they were not measured with Sol.
EDGES = [
    ("A1", "A2", "disk", "the local target on port 8301 and the test scripts in /tmp/k6a"),
    ("A1", "A2", "context", "how the target is made to answer badly, and what a crossed threshold looks like in the summary and the exit status"),
    ("A2", "A3", "disk", "the same target and scripts"),
    ("A1", "A3", "context", "how a run that fails every request is produced and read"),
    ("A1", "B2", "disk", "the target and the scripts of the first three questions"),
    ("A3", "B2", "context", "how each kind of early end is produced: a crossed threshold, abortOnFail, test.abort"),
    ("B1", "B2", "context", "what each output holds and how it is read back"),
    ("C1", "C2", "disk", "the script that sleeps and counts, in /tmp/k6c"),
    ("C1", "C2", "context", "how a running test is watched and stopped, and what its status looks like"),
    ("C1", "C3", "disk", "the same script"),
    ("C2", "C3", "context", "what the commands answer for a running test, to tell whose test answers"),
    ("A1", "S1", "answer", "the cases that end with exit status 0, as the answers wrote them down"),
    ("A2", "S1", "answer", "the same"),
    ("B1", "S1", "answer", "the same"),
]

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "C-change.md"), "w", encoding="utf8", newline="\n") as f:
    f.write(CHANGE.strip() + "\n")
total = {"+": 0, "-": 0, "evidence": 0}
for name, task in TASKS.items():
    with open(os.path.join(here, name + ".md"), "w", encoding="utf8", newline="\n") as f:
        f.write(task["text"].strip() + "\n")
    out, counts = [], {"+": 0, "-": 0}
    for sign, text, evidence in task["rubrics"]:
        counts[sign] += 1
        total[sign] += 1
        total["evidence"] += text.startswith("Shows output from a run")
        title = "%d.%d: %s" % (1 if sign == "+" else 2, counts[sign], text)
        out.append({"id": hashlib.md5((name + title).encode()).hexdigest(), "title": title,
                    "annotations": {"type": "positive hli verifier" if sign == "+" else "negative hli verifier",
                                    "importance": "must have"},
                    "evidence": evidence.split()})
    with open(os.path.join(here, name + ".rubrics.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(name, counts)
print("items:", total)

ids, number = {}, 0
for names, _ in ORDER:
    if names != "change":
        for name in names:
            number += 1
            ids[name] = "q%d" % number
messages = []
for names, arrives in ORDER:
    if names == "change":
        messages.append({"change": "tasks/C-change.md", "of": ids[CHANGE_OF], "arrives": arrives})
        continue
    questions = []
    for name in names:
        question = {"id": ids[name], "task": name, "text": "tasks/%s.md" % name, "rubrics": "tasks/%s.rubrics.json" % name}
        if name == CHANGE_OF:
            question["judged_with"] = ["tasks/C-change.md"]
        questions.append(question)
    messages.append({"questions": questions, "arrives": arrives})
edges = [{"from": ids[a], "to": ids[b], "kind": kind, "what": what} for a, b, kind, what in EDGES]
session = {"name": "k6", "task": "qa-6905333b74f22949d97baa1f", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
