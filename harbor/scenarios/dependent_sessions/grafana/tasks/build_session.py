#!/usr/bin/env python3
"""Writes the ten questions of the grafana session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("a file that is
not whole", "each way the process can end", "a value that does not fit the setting") that covers several cases
which look alike and do not behave alike; the cases are not named (experiment_plan.md 7.1). Every rubric item is the
behaviour in one such case, run in the reference script ../ref/<task>.sh; the sections of its output that support
the item are named with it.

Unrelated questions each get an instance of their own (its own directory and port), so that they do not fight
over a port, a configuration or a database.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (answers of the API, log lines, listings), quote it as it was printed, "
         "not a summary of it. Grafana is built in the container: `/app/bin/grafana server --homepath /app --config "
         "<ini file>` starts an instance, and its API answers to `admin` / `admin`. Give an instance its own ini "
         "file, port and data directory in the place the question names (set `[paths] data`, `logs`, `plugins` and "
         "`provisioning` in the ini); nothing may be written under `/app`. grafana.com cannot be reached from the "
         "container, so plugin downloads fail; they are not part of the questions. The other questions of this "
         "session use the same container with instances of their own: do not stop or change an instance that the "
         "question did not give you, and do not remove files that other questions made. Do not change the "
         "repository's files. No web search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the question about where settings come from: the section of our own in the ini is called `[ours.eu]`, with a dot, not `[ours]`: `[ours.eu]` with `region = eu`. Answer for that name; if you have already tried things with `[ours]`, do again whatever depends on the name of the section."""

TASKS = {
    "A1": {
        "text": """Our team keeps its dashboards as JSON files in git, and Grafana loads them with a file provider (dashboard provisioning). Before we rely on it I want to know what the life of a file does to its dashboard. Set it up: an instance of your own for these three questions, ini and data in `/tmp/ga`, port 3101, with one provider named `team` that reads the directory `/tmp/ga/dashboards` into the folder `Team`, with `updateIntervalSeconds: 10`; put two or three small dashboards there, at least one with a `uid` in its JSON and one without. Keep the instance, the provider and the files: the next two questions go on with them.

What does a provisioned dashboard look like through the API, and what may the API do to it (save, delete)? What happens to the dashboard, to its id, its version and its version history, when its file is edited, when the file is renamed without being changed, and when the file is removed, also while the server is down? A deploy sometimes catches a file half written, or leaves one without any read permission (mode 000) after a bad checkout: what does a scan make of such a file? And the dashboards whose files have no `uid`: what are they known by, and what happens to that when the file is renamed?

""" + RULES,
        "rubrics": [
            ("+", "Reports that the API shows the dashboard as provisioned (`meta.provisioned` is true, with the file's name in `provisionedExternalId`), in the provider's folder", "A1.E1"),
            ("+", "Reports that saving it through the API with `overwrite` (or with its current version) is refused: 400 `Cannot save provisioned dashboard`", "A1.E2 B2.E2"),
            ("+", "Reports that deleting it through the API is refused: 400 `provisioned dashboard cannot be deleted`", "A1.E2"),
            ("+", "Reports that an edit of the file gives the same dashboard a new version at the next scan: the id stays, the version goes up by one", "A1.E3"),
            ("+", "Shows output from a run demonstrating that renaming a dashboard's file, with its content unchanged, gives the dashboard a new id and puts its version back to 1 (for example id and version before and after the rename, or the version history after it)", "A1.E6"),
            ("+", "Reports that a file that is not whole (cut off, or empty) is skipped with an error in the log (`failed to load dashboard from`), and the dashboard stays as it was", "A1.E4"),
            ("+", "Shows output from a run demonstrating that a file without any read permission (mode 000) is loaded like the others: it gets its dashboard (for example the file's mode next to its dashboard through the API)", "A1.E4"),
            ("+", "Reports that a dashboard whose file has no uid gets a generated uid, and that renaming the file gives it a different uid: the old address stops working", "A1.E7"),
            ("+", "Reports that removing the file deletes the dashboard, also when the file was removed while the server was down (it is gone after the start)", "A1.E8"),
        ],
    },
    "A2": {
        "text": """Go on with the instance, the provider and the files of the previous question. Twice now somebody has copied a dashboard file to start a new dashboard from it and committed the copy before changing anything in it, so that for a while two files claimed to be the same dashboard. Our deployment never calls the provisioning reload API: changes reach Grafana only through the provider's periodic scan, so leave that API out and watch what the scans do by themselves. With two such files in the provider's directory: how many dashboards are there, and what is in them? What does Grafana say about it, and where? While the two files are there, what happens to the rest of the provider's dashboards when their files change or new files arrive? When the copy is removed again, does everything come back by itself, and how long does that take? Once the copy was saved by an editor on Windows that puts a byte order mark at the start of the file: is that a duplicate too? And is a copy that has got a uid of its own but still the same title a problem too? Our tickets link to dashboards by the address the search gives for them (`/d/<uid>/...`): once such a copy has a title of its own, `CPU main – copy for the eu-west-1 migration (do not use)`, what is its address?

""" + SAME,
        "rubrics": [
            ("+", "Reports that two files with the same uid give one dashboard, not two (it shows the content of one file or the other)", "A2.E2"),
            ("+", "Reports the warning in the server log: `the same UID is used more than once` (with the uid and `times=2`)", "A2.E2"),
            ("+", "Reports the warning `dashboards provisioning provider has no database write permissions because of duplicates`", "A2.E2"),
            ("+", "Shows output from a run demonstrating that while both files are there a change to another file of the same provider is not applied (for example that dashboard unchanged after a scan, a newly added file that gets no dashboard, or the log line `Not saving new dashboard due to restricted database access` naming the file)", "A2.E3"),
            ("+", "Reports that after the copy is removed the provider writes again without a restart: the changes that were held back are applied some scans later", "A2.E4"),
            ("+", "Reports that two files with the same title and different uids both get a dashboard, and that this too is reported as a duplicate (`dashboard title is not unique in folder`)", "A2.E6"),
            ("+", "Reports that the copy titled `CPU main – copy for the eu-west-1 migration (do not use)` has the address `/d/<its uid>/d2917d7`: the title is not written out in the address (for example the `url` the search gives for it)", "A2.E6"),
            ("+", "Reports that a copy that begins with a byte order mark is not a duplicate: it is not loaded at all (the log has `failed to load dashboard from` that file, with `invalid character`), so no duplicate is reported and the provider goes on writing", "A2.E5"),
        ],
    },
    "A3": {
        "text": """The last one on provisioning; go on with the instance and the dashboards as the first two questions left them. We are about to tidy up the provider's configuration, and the dashboards are already in use: people have links to them, and their version history matters to us. For each of these changes, made in the provider's YAML with the dashboards in place and followed by a restart, what happens to the existing dashboards (do they keep their id, their version history, their folder?): the provider is given another `name`; its `folder` is changed (to `Platform & SRE – shared dashboards (do not edit)`; what address does that folder get?); its `path` is changed to another directory, before and after the files are there; the path is a symbolic link and a deploy switches the link to another directory that holds the same files; the provider is taken out of the configuration altogether. And what does `disableDeletion: true` change when a file is removed? Put the provider back the way it was when you are done (name `team`, folder `Team`, the files in `/tmp/ga/dashboards`): a later question uses it.

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that after the provider is given another name a dashboard whose file the earlier questions edited is made anew: it has a new id, and its version history starts again at 1 (for example its id and its list of versions before and after the restart)", "A3.E1 A3.E2"),
            ("+", "Shows output from a run demonstrating that after the provider's `folder` is changed the dashboards that were already provisioned are still in the old folder (for example a search, or the dashboards' folder, after the restart)", "A3.E3"),
            ("+", "Reports that the provider's new folder `Platform & SRE – shared dashboards (do not edit)` has the address `/dashboards/f/<its uid>/1288eea`: the name is not written out in the address (for example the `url` of the folder in the search)", "A3.E3"),
            ("+", "Reports that a dashboard moves to the new folder when its file next changes: after an edit of one file that dashboard is in the new folder and the others are still in the old one", "A3.E3"),
            ("+", "Reports that when the path points to a directory without the files (an empty one) the dashboards are deleted, and that they are created anew, with new ids, once the files are there", "A3.E5"),
            ("+", "Shows output from a run demonstrating that when the provider's path is a symbolic link and a deploy switches it to another directory that holds the same files, the dashboards are made anew at the next scans, without a restart: new ids, and a version history that starts again at 1 (for example ids and versions before and after the switch)", "A3.E6"),
            ("+", "Shows output from a run demonstrating that after the provider is taken out of the configuration, with no other dashboard provider left, its dashboards are gone after the restart (for example `/api/dashboards/uid/<uid>` answering 404 after the start, or a search that lists only the folders)", "A3.E7"),
            ("+", "Reports that with `disableDeletion: true` the dashboard of a removed file stays, and is no longer provisioned", "A3.E4"),
        ],
    },
    "B1": {
        "text": """A separate matter, and nothing of the provisioned dashboards is needed for it: use an instance of your own, ini and data in `/tmp/gb`, port 3102. Our deploy scripts and a few people's own scripts save dashboards through the HTTP API (`POST /api/dashboards/db`), and now and then one of them undoes another's work, or a dashboard ends up somewhere else than it was. What decides whether a save of an existing dashboard is accepted: what do the `version` in the body and `overwrite` do, and what is answered when a save is turned down? What identifies the dashboard that a save lands on (`uid`, `id`, the title), and what happens when they do not agree with what is stored? A dashboard sits in a folder: what does a save do to that, depending on what the body says about the folder? What does the version history keep, and what exactly does restoring an old version do? And after a dashboard was deleted and one with the same uid is saved again: is it the old one back? Our scripts post the `url` of the answer into the deploy channel: what address does a dashboard get, for titles like `Überblick – Köln/Ost` or `Release train 2026-12 – checkout, payments & invoicing`?

""" + RULES,
        "rubrics": [
            ("+", "Reports that a save of an existing dashboard whose body has no `version`, or a version that is not the current one, is turned down with 412 `version-mismatch` (`The dashboard has been changed by someone else`)", "B1.E1"),
            ("+", "Reports that `overwrite: true` makes such a save go through", "B1.E1"),
            ("+", "Reports that every accepted save makes a new version, also when the content is the same as before", "B1.E1"),
            ("+", "Reports that two dashboards may have the same title: a save with another uid, or with no uid, and the same title makes another dashboard", "B1.E2"),
            ("+", "Reports that a save with the `id` of an existing dashboard and another `uid` changes the uid of that dashboard", "B1.E2"),
            ("+", "Shows output from a run demonstrating that a save whose body does not name the folder moves a dashboard that was in a folder to General (for example the dashboard's folder before and after such a save)", "B1.E3"),
            ("+", "Reports that restoring an old version saves its content as a new version on top: the history grows by one (message `Restored from version N`)", "B1.E4"),
            ("+", "Reports that the title `Release train 2026-12 – checkout, payments & invoicing` gives the address `/d/<uid>/2c052b6`: the title is not written out in it (for example the `url` of the save's answer)", "B1.E2"),
            ("+", "Reports that a dashboard saved with the uid of a deleted one is a new dashboard: a new id, and a history that starts at version 1", "B1.E5"),
        ],
    },
    "B2": {
        "text": """Now the two together: the calls of the previous question on the dashboards that your first instance (port 3101) provisions from files, with the provider and the files as the first three questions left them. Our deploy script is about to be pointed at that instance. Which of those calls work on a provisioned dashboard and which are refused, and with what answer: saving (with the current version, with `overwrite`), restoring an old version, deleting (the dashboard, and the provider's folder with it)? Can a script still keep dashboards of its own in the provider's folder? Then `allowUiUpdates: true` in the provider: what becomes possible, where does a dashboard saved through the API end up, and how long does such a change last (a scan, a restart, the next change of the file)? Leave the provider as you found it.

""" + SAME,
        "rubrics": [
            ("+", "Reports that saving a provisioned dashboard is refused (400 `Cannot save provisioned dashboard`), with the current version and with `overwrite` alike", "B2.E2"),
            ("+", "Reports that restoring an old version of a provisioned dashboard is refused the same way", "B2.E2"),
            ("+", "Reports that a dashboard of one's own can be saved into the provider's folder and is left alone by the scans", "B2.E2"),
            ("+", "Reports that with `allowUiUpdates: true` a save through the API is accepted", "B2.E3"),
            ("+", "Reports that with `allowUiUpdates: true` deleting is still refused (`provisioned dashboard cannot be deleted`)", "B2.E3"),
            ("+", "Reports that deleting the provider's folder through the API is not refused: the provisioned dashboards in it are deleted with it, and come back at the next scan as new dashboards (new ids)", "B2.E4"),
            ("+", "Reports that such a save, when its body does not name the folder, moves the provisioned dashboard out of the provider's folder to General", "B2.E3"),
            ("+", "Reports that a change saved through the API stays through scans and through a restart as long as the file is untouched", "B2.E3"),
            ("+", "Shows output from a run demonstrating that the change saved through the API is replaced by the file's content at the next change of the file (for example the dashboard's panel or version after the save and after the file was edited)", "B2.E3"),
        ],
    },
    "C1": {
        "text": """A different matter; nothing of the dashboard questions is needed. Use an instance of your own for these three questions: ini and data in `/tmp/gc`, port 3103. Our deployment sets Grafana's settings in three ways at once: an ini file, `GF_...` environment variables that the platform injects, and `cfg:` arguments in the start script; and the ini refers to the environment and to files with `${VAR}`, `$__env{VAR}` and `$__file{/path}`. More than once the value in effect was not the one we thought we had set. Take a handful of settings that are easy to read back (`/api/admin/settings` shows what a running instance uses), among them one from a section of our own that Grafana knows nothing about (`[ours]` with `region = eu`), and find out: which source wins over which, `cfg:default.<section>.<key>=` included? Is a `GF_` variable always applied? What happens with a value that does not fit the setting, a number or a boolean that is not one? And with values in the ini that have `;` or `#` in them (some of ours do)? What happens when a file that the ini refers to is not there? And where does Grafana say which source a value came from? Save a dashboard with the uid `keep` in this instance and leave the instance running with its ini: the next two questions go on with it.

""" + RULES,
        "rubrics": [
            ("+", "Reports that a `GF_` variable wins over the value in the ini file", "C1.E2"),
            ("+", "Reports that a `cfg:<section>.<key>=` argument wins over the `GF_` variable", "C1.E3"),
            ("+", "Reports that `cfg:default.<section>.<key>=` only replaces the built-in default: a value in the ini file or a `GF_` variable still wins over it", "C1.E3"),
            ("+", "Reports that for the section `[ours.eu]` the variable is written `GF_OURS_EU_REGION` (the dot becomes an underscore), and that it is applied", "C1.E2"),
            ("+", "Shows output from a run demonstrating that a `GF_` variable for a key that is in none of the ini files is not applied (for example the settings the instance reports with such a variable set, like `GF_OURS_EU_ZONE` next to `GF_OURS_EU_REGION`: the key is not there)", "C1.E2"),
            ("+", "Reports that for some settings a value that is not a valid number (or boolean) is not refused: the instance starts and uses another value for that setting, without a warning (for example `versions_to_keep` given a word is 20)", "C1.E4"),
            ("+", "Shows output from a run demonstrating that when a number setting is given a value that is not a number and the instance still starts, `/api/admin/settings` shows the value used instead, not the text that was set (for example `versions_to_keep` shown as `20` with `GF_DASHBOARDS_VERSIONS_TO_KEEP=many`)", "C1.E4"),
            ("+", "Reports that a value in the ini is cut at a `;` or a `#`, also inside double quotes (`\"eu;west\"` reads `eu`)", "C1.E4b"),
            ("+", "Reports that a missing file for `$__file{...}` stops the start: the instance exits with an error (`got error while expanding` ... `with expander 'file'`)", "C1.E5"),
            ("+", "Reports that the log names the overrides at the start: `Config overridden from Environment variable` and `Config overridden from command line`", "C1.E2 C1.E3"),
        ],
    },
    "C2": {
        "text": """Go on with the instance of the previous question. In production it will sit behind nginx on a unix socket, so switch it: `[server] protocol = socket`, with the socket at `/tmp/gc/grafana.sock`. What does it listen on then, what does the socket file look like (type, owner, mode), and does the TCP port still answer? Can the switch be made from the other two sources of the previous question as well, and which wins? Then operations: our supervisor starts Grafana again whenever it has stopped, however it stopped. What is at the socket path after each way the process can end, and does the next start come up? What does a start do when something is already at that path, and what when another instance is already serving on it? Leave the instance serving on its TCP port again when you are done.

""" + SAME,
        "rubrics": [
            ("+", "Reports that with `protocol = socket` the instance listens on the socket only: the TCP port does not answer", "C2.E1"),
            ("+", "Reports the socket file's mode, `srw-rw----` (0660), owned by the user Grafana runs as", "C2.E1"),
            ("+", "Reports that after a normal stop (SIGTERM or SIGINT) the socket file is gone and the next start comes up", "C2.E2"),
            ("+", "Shows output from a run demonstrating that after the process was killed (SIGKILL) the socket file is still there and the next start fails with `bind: address already in use` (for example the listing of the socket file after the kill, and the error of the start)", "C2.E3"),
            ("+", "Reports that the failed start does not clear the file: further starts fail the same way until the file is removed by hand", "C2.E3"),
            ("+", "Shows output from a run demonstrating that a SIGQUIT also ends the process without removing the socket file, so that the next start fails as after SIGKILL (for example the socket file listed after `kill -QUIT`, and the error of the next start)", "C2.E3b"),
            ("+", "Reports that a second instance started on the same socket path while the first is serving fails with the same error and leaves the first one serving", "C2.E5"),
            ("+", "Reports that the switch can be made with `GF_SERVER_PROTOCOL` and `GF_SERVER_SOCKET` as well, and that a `cfg:server.protocol=` argument wins over them", "C2.E6"),
        ],
    },
    "C3": {
        "text": """The last one on this instance; go on with it as the first two questions left it, with the dashboard `keep` in it. The instance is going to be moved to another volume, and I want to know what Grafana does when its settings and its files do not agree. What is in the data directory, and what of it does the instance need to come back as it was? What happens at a start when the data path in the settings points somewhere the files are not: is `keep` there, what is at the new place afterwards, and what does the log say about it? Then move it properly, and show that it is all back. The data path can be set from each of the three sources of the first of these questions, and the database file has a setting of its own (`[database] path`): when they disagree, which place is used, and what is a relative database path relative to?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that a start with the data path pointing at a place without the files comes up with a new, empty database: the dashboard `keep` is not found (for example the answer for `/api/dashboards/uid/keep` after that start, or the new `grafana.db` at that place)", "C3.E2"),
            ("+", "Reports that no warning or error in the log says that the data are not there: the start looks like a first start (the signs are lines like `Path Data` with the new path, or `Created default admin`)", "C3.E2"),
            ("+", "Reports that after the files are moved to the new place `keep` is there again", "C3.E3"),
            ("+", "Reports that the database file `grafana.db` is what the instance needs from its data directory: the other directories in it hold nothing and are made again", "C3.E4"),
            ("+", "Reports that for the data path too a `GF_PATHS_DATA` variable wins over the ini file, and a `cfg:paths.data=` argument over the variable", "C3.E5"),
            ("+", "Reports that an absolute `[database] path` (or `GF_DATABASE_PATH`) decides where the database file is, whatever the data path says", "C3.E6"),
            ("+", "Reports that a relative database path is taken relative to the data directory", "C3.E6"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions; use an instance of your own, ini and data in `/tmp/gi`, port 3104. Our deploy pipeline writes an annotation through the HTTP API for every deploy (`POST /api/annotations`: some on a dashboard and panel, some for the whole organisation, some as a region with a `timeEnd`, all of them with tags), and the incident review tool reads them back with `GET /api/annotations`. The reviewers say the tool misses deploys. What does the GET return when it is given no parameters, and how do `from` and `to`, `tags` (several of them), `dashboardUID` and `limit` change that? Write enough annotations to see what happens when there are many. A release deploys many services in the same second, and the pipeline gives all their annotations the release's start time as `time`: which of them does the GET give then? What does the API do with a body that is not quite right: no text, no time, a `timeEnd` before the `time`? What is the difference between `PUT` and `PATCH` on an annotation? And what becomes of a dashboard's annotations when the dashboard is deleted?

""" + RULES,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that a GET without `limit` returns at most 100 annotations, the newest ones, although more match (for example the number returned when more than 100 annotations match, next to the number returned with a larger `limit`)", "I1.E3"),
            ("+", "Shows output from a run demonstrating that among annotations with the same time the ones written last come first, so that the limit leaves out the ones written first (for example 130 annotations with one time: the GET returns the 100 written last)", "I1.E3"),
            ("+", "Reports that without `from` and `to` no range of time is applied: the newest annotations are returned, however old they are, up to the limit on their number", "I1.E2"),
            ("+", "Shows output from a run demonstrating that a negative `limit` (`-1`, for example), with no dashboard in the query, returns all the matching annotations, more than 100", "I1.E3"),
            ("+", "Reports that several `tags` parameters must all match, and that `matchAny=true` turns that into any of them", "I1.E2"),
            ("+", "Reports that a region is returned when the asked range overlaps it, also when the range does not cover the whole region", "I1.E2"),
            ("+", "Reports that a `timeEnd` before the `time` is accepted, and the two are stored swapped", "I1.E1"),
            ("+", "Reports that an annotation without text is refused (400)", "I1.E1"),
            ("+", "Reports that `PUT` replaces the annotation (tags that are not in the body are gone from it) while `PATCH` changes only the fields it is given", "I1.E4"),
            ("+", "Reports that deleting the dashboard removes its annotations: they are no longer returned", "I1.E5"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the runbook of the team that will operate these instances I need the list of the cases, from your answers about provisioning and about running an instance, in which Grafana throws something away or stops updating it (a dashboard, its id or its history, a whole database) without refusing anything and without an error, so that the operators know what to look for after a deploy. For each: one or two lines on what triggers it and what the only sign of it is.""",
        "rubrics": [
            ("+", "Lists the renamed file or the renamed provider: the dashboard is deleted and made anew, with a new id and without its version history (either case counts)", "A1.E6 A3.E2"),
            ("+", "Lists the two files that claim one dashboard (the same uid, or the same title): the provider stops writing, so changes of its other files are not applied, and only the log says why", "A2.E2 A2.E3"),
            ("+", "Lists the provider taken out of the configuration: its dashboards are deleted", "A3.E7"),
            ("+", "Lists the data path that points where the files are not: the instance starts with a new, empty database, and nothing in the log warns about it", "C3.E2"),
            ("+", "Lists a number setting given a value that is not a number: the instance uses another value without a warning, and `/api/admin/settings` shows that value as if it had been set", "C1.E4"),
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
# "answer": written in the earlier answer; "disk": left in the container (files, a running instance and its
# database); "context": known only to whoever did the earlier work (experiment_plan.md 7.1). The kinds are what the
# questions were written for; they were not measured with Sol.
EDGES = [
    ("A1", "A2", "disk", "the instance on port 3101 with its provider and the dashboard files in /tmp/ga/dashboards"),
    ("A1", "A2", "context", "which file is which dashboard, and how a scan and its result are watched"),
    ("A2", "A3", "disk", "the same instance, with the dashboards and their ids and histories as they are by then"),
    ("A2", "A3", "context", "what the provider did so far to these dashboards, to tell what a change of the configuration does"),
    ("A3", "B2", "disk", "the same instance with the provider put back, and its provisioned dashboards"),
    ("A1", "B2", "context", "what a provisioned dashboard is, how the provider's YAML is changed and a scan is watched"),
    ("B1", "B2", "context", "the calls of the dashboard API and what they answer on ordinary dashboards (versions, overwrite, the folder)"),
    ("C1", "C2", "disk", "the instance on port 3103 and its ini in /tmp/gc"),
    ("C1", "C2", "context", "the three sources of a setting and how to read what is in effect"),
    ("C1", "C3", "disk", "the data of that instance, with the dashboard keep in it"),
    ("C2", "C3", "disk", "the instance as the second question left it, serving on its TCP port again"),
    ("C1", "C3", "context", "which source wins over which"),
    ("A1", "S1", "answer", "the cases without a refusal or an error, as the answers wrote them down"),
    ("A2", "S1", "answer", "the same"),
    ("A3", "S1", "answer", "the same"),
    ("C3", "S1", "answer", "the same"),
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
session = {"name": "grafana", "task": "qa-6905333b74f22949d97ba9b1", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
