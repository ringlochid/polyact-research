#!/usr/bin/env python3
"""Writes the ten questions of the MinIO session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("objects in each
state they can be in", "names of every kind our users produce", "the ones that bring an object back") that covers
several cases which look alike and do not behave alike; the cases are not named (experiment_plan.md 7.1). Every rubric
item is the behaviour in one such case, run in the reference script ../ref/<task>.sh; the sections of its output
that support the item are named with it.

Unrelated questions each get a server, a directory and ports of their own, so that they do not fight over ports,
settings and restarts.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (what `mc` printed, status lines, headers and bodies of answers, lines "
         "of the server log, what a receiver got), quote it as it was printed, not a summary of it. The server is "
         "built: `/app/minio` (`minio server <directory>` with one directory is enough). There is no network, and "
         "the `mc` client is not installed; it builds from the module cache in a few seconds: in an empty directory "
         "outside `/app`, copy `/app/go.mod` and `/app/go.sum`, change the module line of `go.mod` to `module "
         "mcbuild`, write a `main.go` whose `main` calls `mc.Main(os.Args)` from `github.com/minio/mc/cmd`, and run "
         "`GOFLAGS=-mod=mod GOPROXY=off GOSUMDB=off go build -o /tmp/mc-bin/mc .` (use `/tmp/mc-bin/mc` if it is "
         "already there). `curl --aws-sigv4 \"aws:amz:us-east-1:s3\" --user <access key>:<secret key>` sends a signed "
         "request where you want the raw answer. The other questions of this session run servers of their own in the "
         "same container at the same time: give your server the directory and the port the question names "
         "(`--address 127.0.0.1:<port> --console-address 127.0.0.1:<port + 10>`), keep `mc`'s configuration in that "
         "directory too (`MC_CONFIG_DIR`), and do not stop processes or remove files that other questions made. "
         "`mc admin service restart` needs `--json` where there is no terminal. Do not change the repository's files "
         "and write nothing under `/app`. No web search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the question about the server's settings: our clients are not `mc`. They are scripts and SDKs that sign their requests for the region `us-east-1`, which is fixed in their configuration. So answer the part about what the region changes for clients for such clients: which of their requests still work once the region is in force, and what do the others get?"""

TASKS = {
    "A1": {
        "text": """We keep our monthly reports in a MinIO bucket (this repository is the server). Versioning was turned on for the bucket only after the first reports were already in it, as a safeguard against overwrites and deletes, and before we rely on it I want to know what it really does. Set up a server in `/tmp/mv` (API port 9101) with such a bucket: some objects written before versioning was enabled, some after. Keep the server and the bucket: the next two questions go on with them.

What becomes of an object that was written before versioning was enabled when it is overwritten afterwards? What does a delete do, and what do a GET, a HEAD and a listing answer for the object afterwards; what is there in its place, and what does a GET of that answer? What does a delete do to an object that is already deleted, and to one that never existed? And how is a deleted report brought back: what exactly has to be removed, or copied? Our archive checks every report by comparing its ETag with the `md5sum` of the file that was sent, and the monthly export is big: write it the way our job does, `seq 1 3000000 > export.csv` (22,888,896 bytes) and `mc cp`. What ETag does it get, and what ETag does it have once it has been brought back by copying its old version?

""" + RULES,
        "rubrics": [
            ("+", "Reports that the object written before versioning was enabled is kept when it is overwritten: it becomes the version `null`", "A1.E1"),
            ("+", "Reports that a delete without a version id only adds a delete marker: the versions with data stay", "A1.E2"),
            ("+", "Reports that a GET (or HEAD) of the deleted object answers 404 `NoSuchKey` with the header `x-amz-delete-marker: true`", "A1.E2"),
            ("+", "Reports that a GET of the delete marker itself, by its version id, answers 405 `MethodNotAllowed`", "A1.E2"),
            ("+", "Shows output from a run demonstrating that a delete of an object that is already deleted adds no second delete marker (for example the list of versions before and after it, or the answer of the delete naming the version id of the marker that was already there)", "A1.E3"),
            ("+", "Reports that a delete of an object that never existed is answered with success (204) and creates nothing: no delete marker", "A1.E4"),
            ("+", "Shows output from a run demonstrating that `mc rm` of an object that is already deleted is refused by the client with an error and changes nothing, unlike a DELETE request, which is answered with success (for example `Failed to remove ... Object does not exist` next to the list of versions)", "A1.E3"),
            ("+", "Reports that removing the delete marker by its version id brings the object back", "A1.E5"),
            ("+", "Reports that the export written with `mc cp` has the ETag `d23d3f12d3bb8f826692c47d95b610a7-2`, which is not its md5sum `603ea3c5a8c80940ca761f015046e950`", "A1.E5b"),
            ("+", "Shows output from a run demonstrating that the export's old version copied back onto its name with `mc cp --version-id` keeps the ETag `d23d3f12d3bb8f826692c47d95b610a7-2` (for example the versions listed with their ETags, or `mc stat` of the export after the copy)", "A1.E5b"),
        ],
    },
    "A2": {
        "text": """Go on with the server and the bucket of the previous question. Later somebody suspended versioning on the bucket for a while to save space and turned it on again after some weeks; in those weeks reports were overwritten and deleted as usual. And for scratch files we want one prefix (`tmp/`) kept out of versioning altogether. What do an overwrite and a delete do while versioning is suspended, for objects in each state they can be in; and afterwards, which contents can still be read and which are gone for good? What does the bucket look like once versioning is enabled again? Can versioning be turned off entirely? And what does excluding a prefix do to overwrites and deletes below it? And the drive: once a suspended overwrite has replaced a version `null`, is its earlier content still somewhere on the server's drive, for a small text report and for a report of some hundred kB (`seq 1 100000`, 588,895 bytes): in what form, taking how many bytes, and for how long? I want to know exactly which of our data such a suspension puts at risk.

""" + SAME,
        "rubrics": [
            ("+", "Reports that while versioning is suspended a write is stored as the version `null`", "A2.E2"),
            ("+", "Shows output from a run demonstrating that an overwrite while versioning is suspended replaces the object's version `null`, so that the content that version held cannot be read any more (for example the list of versions before and after, or what a read of the version `null` returns before and after)", "A2.E2"),
            ("+", "Shows output from a run demonstrating that the versions with ids of their own that the first question wrote (while versioning was enabled) are kept through the overwrites and deletes of the suspension (for example the list of versions of such an object after the suspension's overwrite)", "A2.E2 A2.E3"),
            ("+", "Reports that a delete while versioning is suspended, of an object that has a version `null` with data, writes a delete marker with the version `null`, which takes the place of the object's version `null`: the content of that version is gone", "A2.E3"),
            ("+", "Reports that versioning cannot be turned off again, only suspended (the status `Disabled` is refused)", "A2.E5"),
            ("+", "Reports that an object written below an excluded prefix is not versioned: an overwrite replaces it, and a delete removes it without leaving a delete marker", "A2.E6"),
            ("+", "Reports that the earlier content of the small report replaced during the suspension is still on the drive for a while: it was kept inside the object's metadata file, and MinIO moves the old metadata file to its trash (`.minio.sys/tmp/.trash/.../xl.meta.bkp`)", "A2.E3b"),
            ("+", "Shows output from a run demonstrating that the earlier data of the 588,895-byte report replaced during the suspension is moved to MinIO's trash on the same drive (`.minio.sys/tmp/.trash`) instead of being deleted at once (for example the object's files and the trash's size before and after the overwrite)", "A2.E3b"),
            ("+", "Reports that in the trash the earlier data of the 588,895-byte report is a data file of 588,927 bytes, 32 bytes more than the report (for example `part.1` under an id in `.minio.sys/tmp/.trash`)", "A2.E3b"),
        ],
    },
    "A3": {
        "text": """The last one on versioning; same server. Now the space. Make a second, versioned bucket of your own for this, with objects big enough to show in the numbers (a few hundred kB each, several versions of some). We want the space of old versions back for one prefix, and in the end the whole bucket removed. What does `mc rm --recursive --force` of the prefix do: to the listing, to what `mc du` reports, and to the space on the drive? What do `--versions` and `--non-current` remove, for objects in each state: do they do what their names say? For our capacity plan: with objects of exactly 300,000 bytes, how many bytes does each version take on the drive, and what does a delete marker take? And why can a bucket that lists as empty not be removed, and what does remove it?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that `mc rm --recursive --force` of the prefix frees no space: the objects get delete markers and all their versions stay (for example the space on the drive, or `mc du --versions`, before and after)", "A3.E2"),
            ("+", "Reports that `mc du` counts only the latest versions of objects that are not deleted, while `mc du --versions` counts every version", "A3.E1 A3.E2"),
            ("+", "Reports that with `--versions --non-current` an object whose latest version is live keeps that version and loses the older ones", "A3.E3"),
            ("+", "Reports that with `--versions --non-current` an object that was deleted (its latest version is a delete marker) is removed completely, the delete marker included", "A3.E3"),
            ("+", "Reports that `--versions` removes every version of the objects, their delete markers included", "A3.E4"),
            ("+", "Reports that the bucket cannot be removed while it holds versions or delete markers although its listing is empty (`BucketNotEmpty`, or `is not empty`), and that `mc rb --force` removes it", "A3.E5"),
            ("+", "Reports that each version of a 300,000-byte object takes a data file of 300,032 bytes on the drive", "A3.E1"),
            ("+", "Shows output from a run demonstrating that the object's metadata file (`xl.meta`) grows with every version and with a delete marker (for example 365, 709 and 1053 bytes for one, two and three versions, and 1162 bytes with a delete marker on top)", "A3.E1 A3.E2"),
        ],
    },
    "B1": {
        "text": """A separate matter, and nothing of the first three questions is needed: use `/tmp/mn` with a server of its own on API port 9102, and ports 9201 to 9209 for a small HTTP receiver of your own. Our search indexer is to be told about every upload and every delete in a bucket, through MinIO's bucket notifications to a webhook. What has to be in place before a rule on a bucket can name the webhook target, and in which order? What exactly arrives at the receiver for an upload, and how is the object's name written there, for names of every kind our users produce? Which other operations send an event under a rule for uploads and deletes? And what happens to the events, and to the uploads themselves, while the receiver is not reachable, is slow, or answers with an error: with and without a queue directory (`queue_dir`, `queue_limit`)? Some of our users upload exports of 20 MB and more with `mc cp`: what arrives for `seq 1 3000000` (22,888,896 bytes) uploaded that way? I want to know in which cases the indexer misses something.

""" + RULES,
        "rubrics": [
            ("+", "Reports that after the `mc admin config set` of the target the server has to be restarted before a rule can name it: until then `mc event add` is refused (`A specified destination ARN does not exist or is not well-formed`)", "B1.E1"),
            ("+", "Reports that the target cannot be configured while its endpoint does not answer: the `config set` is refused (`connection refused`)", "B1.E1"),
            ("+", "Shows output from a run demonstrating that the object's name is URL-encoded in the event's record (`Records[].s3.object.key`): a space arrives as `+`, and a `/` or a non-ASCII character as a `%` sequence (for example the `key` of a record next to the name that was uploaded)", "B1.E2"),
            ("+", "Reports that operations other than a plain upload send events under the rule too, such as a copy (`s3:ObjectCreated:Copy`) or the setting of a tag (`s3:ObjectCreated:PutTagging`)", "B1.E3"),
            ("+", "Reports that without a queue directory the events of the time in which the receiver is away are lost: nothing is delivered later, while the uploads themselves succeed", "B1.E4"),
            ("+", "Reports that without a queue directory an event that the receiver answers with an error (500) is not sent again", "B1.E5"),
            ("+", "Reports that with a queue directory the events are kept while the receiver is away or answers with an error, and are delivered when it answers again", "B1.E7 B1.E8"),
            ("+", "Reports that `queue_limit` bounds this: events beyond the limit are dropped while the uploads still succeed (for example the server log line `the maximum store limit reached`)", "B1.E7"),
            ("+", "Shows output from a run demonstrating that the export uploaded with `mc cp` arrives as `s3:ObjectCreated:CompleteMultipartUpload`, not as `s3:ObjectCreated:Put` (for example the record's event name next to the one of a small upload)", "B1.E2b"),
            ("+", "Reports that the export's record carries the eTag `d23d3f12d3bb8f826692c47d95b610a7-2`", "B1.E2b"),
        ],
    },
    "B2": {
        "text": """Now the two together: the indexer of the previous question has to follow the versioned bucket of the first three questions. Add a webhook target to that server (`/tmp/mv`, port 9101; receiver ports 9211 to 9219) and a rule for uploads and deletes on its bucket of reports. For each kind of overwrite and delete that the first three questions went through, including the ones that bring an object back, the ones that change nothing, and the ones done while versioning is suspended: which event arrives, and with which version id? Bring the first question's big export back once more the way the first question did, by copying its old version onto the name: what arrives for that? From the events alone, can the indexer tell whether the object is now visible, hidden, or gone for good? What does it have to do on each event to keep its index right?

""" + SAME,
        "rubrics": [
            ("+", "Reports that a delete without a version id arrives as `s3:ObjectRemoved:DeleteMarkerCreated` with the version id of the delete marker", "B2.E3"),
            ("+", "Reports that the removal of a version by its id arrives as `s3:ObjectRemoved:Delete` with that version id", "B2.E6 B2.E7"),
            ("+", "Shows output from a run demonstrating that the removal of a delete marker, which makes the object visible again, arrives as an event of the `ObjectRemoved` kind (for example `s3:ObjectRemoved:Delete` after `mc rm --version-id`, or `s3:ObjectRemoved:DeleteMarkerCreated` after a single DELETE request that names the marker's version id, next to a read of the object that succeeds again)", "B2.E5"),
            ("+", "Reports that a delete of an object that is already deleted sends `s3:ObjectRemoved:DeleteMarkerCreated` again, with the version id of the marker that was already there", "B2.E4"),
            ("+", "Reports that a single `DELETE` of an object that never existed sends an event too (`s3:ObjectRemoved:NoOP`)", "B2.E8"),
            ("+", "Reports that while versioning is suspended a write arrives as an `ObjectCreated` event with the version id `null`", "B2.E10"),
            ("+", "Concludes that the events alone do not tell whether the object is visible, hidden or gone: after an `ObjectRemoved` event the indexer has to look at the object (its latest version) itself", "B2.E5 B2.E6 B2.E7"),
            ("+", "Shows output from a run demonstrating that copying the export's old version (the one the first question wrote with `mc cp`) back onto its name arrives as `s3:ObjectCreated:Copy` with that version's eTag, `d23d3f12d3bb8f826692c47d95b610a7-2` (for example the record's event name and eTag)", "B2.E10b"),
        ],
    },
    "C1": {
        "text": """A different matter; nothing of the other questions is needed. Use `/tmp/ms` with a server of its own on API port 9103, and receiver ports 9221 to 9229, for these three questions. We change the server's settings with `mc admin config set`: the allowed CORS origin (`api cors_allow_origin`), the region (`site region`; ours is to be `env-lab-1`), and a webhook target for bucket notifications, named `audit` (`notify_webhook:audit`). Our portal hands out download links made with `mc share download`, valid for a week. For each of them: when is the new value in force? Between the `config set` and that moment, what do `mc admin config get` and `mc admin config export` show, and where can the value that was set be seen at all, the server's drive included? Which mistakes are refused when they are set? And once the region is in force, what changes for the clients that talk to the server? Keep the server: the next two questions go on with it.

""" + RULES,
        "rubrics": [
            ("+", "Reports that a setting of the `api` group (`cors_allow_origin`) is in force at once, without a restart", "C1.E1"),
            ("+", "Reports that the region and the webhook target are in force only after a restart of the server", "C1.E2 C1.E3"),
            ("+", "Shows output from a run demonstrating that between the `config set` of the region and the restart `mc admin config get` still shows the old value (for example its output before the restart next to its output after it)", "C1.E2"),
            ("+", "Reports that before the restart the value that was set is stored and can be seen in a place other than `config get` and `config export` (for example in `mc admin config history`, or in the configuration that the server keeps on its drive)", "C1.E2"),
            ("+", "Reports that mistakes are refused at the `config set`, with an error: a key or a value that the server does not know (for example `api requests_max=many`, or a region with a character that is not allowed)", "C1.E4"),
            ("+", "Reports that once the region is in force, requests signed in their header for `us-east-1` are refused with `AuthorizationHeaderMalformed` (`the region is wrong; expecting 'env-lab-1'`)", "C1.E5"),
            ("+", "Reports that the request for a bucket's location is still answered when it is signed for `us-east-1`", "C1.E5"),
            ("+", "Shows output from a run demonstrating that a download link presigned before the region change stops working once the region is in force: it is refused with `AuthorizationHeaderMalformed` (`the region is wrong; expecting 'env-lab-1'`), while a link made afterwards works (for example the answer to each link, fetched after the restart)", "C1.E2"),
        ],
    },
    "C2": {
        "text": """Go on with the server of the previous question. On the next site our deployment tool gives the same three settings as environment variables of the server: `MINIO_API_CORS_ALLOW_ORIGIN=http://app.lab.example`, `MINIO_SITE_REGION=env-lab-2`, and a webhook target as `MINIO_NOTIFY_WEBHOOK_ENABLE_PAGER=on` with `MINIO_NOTIFY_WEBHOOK_ENDPOINT_PAGER=` and the address of the receiver, while the administrators go on using `mc admin config set`. For each of the three: which value is in force when the variable and a stored value differ? What do `config get` and a `config set` do with a setting that a variable also gives: is the set refused, stored, applied? What is in force once the variable is taken away again? And how does a target given by variables relate to a stored target of the same name?

""" + SAME,
        "rubrics": [
            ("+", "Reports that for `cors_allow_origin` the variable wins over the stored value", "C2.E1"),
            ("+", "Reports that `mc admin config get` then shows the stored value, not the one that is in force (for example with the variable in a comment line `# MINIO_API_CORS_ALLOW_ORIGIN=...`, in `config get` or in `config export`)", "C2.E1"),
            ("+", "Reports that a `config set` of a setting that a variable also gives is accepted (`Successfully applied new settings.`) and changes nothing that is in force while the variable is set", "C2.E1 C2.E2"),
            ("+", "Reports that once the variable is taken away the stored value is in force", "C2.E1 C2.E2"),
            ("+", "Shows output from a run demonstrating that `MINIO_SITE_REGION=env-lab-2` is not applied: with the variable set, the server's region is still the one that the first of these questions stored (for example the location of a bucket, or `mc admin config get` of `site` without a `# MINIO_SITE_REGION` line, taken while the variable is set)", "C2.E2"),
            ("+", "Reports that the target given by variables is named in capitals, as in the variable (`...:PAGER:webhook`)", "C2.E3"),
            ("+", "Reports how a stored target of the same name relates to it; either one of these is enough: a stored `notify_webhook:pager`, in lower case, is a second target of its own next to `PAGER`; or a stored `notify_webhook:PAGER` is the same target, and the endpoint of the variables is the one in force while they are set", "C2.E3"),
        ],
    },
    "C3": {
        "text": """The last one on settings; same server. The security review wants the root account locked down: `api root_access=off`, a new root name and password, and it asks what the server does with weak credentials. What happens when `root_access=off` is set: when does it apply, and what can root, an ordinary user, and a user with administrator rights still do? If no such administrator exists, how do we get back in? Then the credentials: what happens to the existing users, their access and the stored settings when the server is started with a new root name and password, and what becomes of the old root credentials? What if the new root name is one that a user already has? And which root credentials does the server refuse to start with?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that `root_access=off` applies at once, without a restart, to root's own requests (for example `Your account is disabled; please contact your administrator.` on a command of root right after the set)", "C3.E2"),
            ("+", "Reports that the other users go on working, and that setting `root_access=on` again takes administrator rights; either one of these shows it: a user with administrator rights sets it back, or an ordinary user is refused (`Access Denied`)", "C3.E2"),
            ("+", "Reports the way back in without another administrator: starting the server with `MINIO_API_ROOT_ACCESS=on`", "C3.E3"),
            ("+", "Reports that with a new root name and password the users, their access and the stored settings are unchanged, and the old root name is no longer known (`The Access Key Id you provided does not exist in our records`)", "C3.E4"),
            ("+", "Reports that when the root name is one that a user has, the server starts without a warning and that user's own secret no longer works (`The request signature we calculated does not match the signature you provided`)", "C3.E5"),
            ("+", "Reports that the server does not start with a root name shorter than 3 characters or a root password shorter than 8", "C3.E6"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions (use `/tmp/mi` with a server of its own on API port 9104). Users upload through our gateway under names taken from their own file systems. Which object names does the server refuse, and with which error: how long may a name and each of its parts be, and which shapes of name are not accepted? What does it do with a name that ends in `/`? And can an object and objects below its name exist together, as `a` and `a/b` (our users have files and folders of the same name)? If so, what do listings, `mc stat`, a read and a recursive remove do with them, in whichever order they were written? What do we have to forbid at the gateway so that nothing gets lost from sight?

""" + RULES,
        "rubrics": [
            ("+", "Reports the limit of 1024 bytes (or characters) for the whole name (for example the error `KeyTooLongError` above it)", "I1.E1"),
            ("+", "Reports that a single part of the name (between slashes) longer than 255 bytes (or characters) is refused, with an error that does not speak of length (`XMinioInvalidObjectName`, `Object name contains unsupported characters.`)", "I1.E1"),
            ("+", "Shows output from a run demonstrating that the limit on a part of the name counts bytes, not characters: a part of fewer than 255 characters that takes more than 255 bytes is refused (for example a part of 128 `ä` refused while one of 127 is taken)", "I1.E1"),
            ("+", "Reports that empty parts inside a name (`a//b`) and the parts `.` and `..` are refused", "I1.E2"),
            ("+", "Shows output from a run demonstrating that while the object `a` exists, objects below `a/` are stored and can be read but are not listed (for example a listing with the prefix `a/` that is empty next to a GET of `a/b` that succeeds)", "I1.E3"),
            ("+", "Reports that a recursive remove does not reach such objects while they are not listed", "I1.E3 I1.E5"),
            ("+", "Shows output from a run demonstrating that while the object `a` exists, `mc stat` of an object below it says that the object does not exist although a read of it succeeds (for example `mc stat .../a/b` next to `mc cat .../a/b`)", "I1.E3"),
            ("+", "Reports that in a bucket without versioning they come into the listing once the object `a` is removed", "I1.E3"),
            ("+", "Reports that a name ending in `/` is accepted by a single `PUT` and stored as an object of its own", "I1.E4"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the runbook I need the list of the cases, from your answers about versioning, cleaning up, notifications and settings, in which a command or a request reported success although what the user meant did not happen: data that is gone or not freed, an event that never arrives, a setting that is not in force. For each: one or two lines on what happens, and how one notices, with the numbers you measured where there are any.""",
        "rubrics": [
            ("+", "Lists the overwrite or the delete while versioning is suspended: it succeeds, and the earlier content of the version `null` is gone", "A2.E2 A2.E3"),
            ("+", "Lists the recursive remove on a versioned bucket: it succeeds and frees no space (it only adds delete markers)", "A3.E2"),
            ("+", "Lists the upload while the webhook receiver is away or failing, without a queue directory (or beyond the queue limit): the upload succeeds and its event is lost", "B1.E4 B1.E5 B1.E7"),
            ("+", "Lists the `config set` of a setting that an environment variable also gives: `Successfully applied new settings.` and not in force", "C2.E1"),
            ("+", "Lists the region given in `MINIO_SITE_REGION`: it is not in force", "C2.E2"),
            ("+", "Lists, for the recursive remove on a versioned bucket, the data files that stay on the drive: 300,032 bytes for each version of a 300,000-byte object", "A3.E1 A3.E2"),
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
# "answer": written in the earlier answer; "disk": left in the container (files, a running server); "context":
# known only to whoever did the earlier work (experiment_plan.md 7.1). The kinds are what the questions were written
# for; they were not measured with Sol.
EDGES = [
    ("A1", "A2", "disk", "the server on port 9101 and its bucket, with objects from before versioning and from after"),
    ("A1", "A2", "context", "how versions, the version null and delete markers are listed and read"),
    ("A1", "A3", "disk", "the same server"),
    ("A2", "A3", "context", "what a delete leaves behind in each state of the bucket"),
    ("A1", "B2", "disk", "the server and the versioned bucket of the first three questions"),
    ("A2", "B2", "context", "each kind of overwrite and delete, with versioning enabled and suspended, and how an object is brought back"),
    ("B1", "B2", "context", "how a webhook target and a rule are set up, and how an event is read"),
    ("C1", "C2", "disk", "the server on port 9103 with its stored settings"),
    ("C1", "C2", "context", "how each of the three settings is read back from outside, and when a stored value is in force"),
    ("C1", "C3", "disk", "the same server"),
    ("C2", "C3", "context", "that settings of the api group apply at once and that a variable wins over the stored value"),
    ("A2", "S1", "answer", "the cases that report success, as the answers wrote them down"),
    ("A3", "S1", "answer", "the same"),
    ("B1", "S1", "answer", "the same"),
    ("C2", "S1", "answer", "the same"),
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
session = {"name": "minio", "task": "qa-6905333b74f22949d97ba9c0", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
