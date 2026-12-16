#!/usr/bin/env python3
"""Writes the ten questions of the sftpgo session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("with as little
as the API accepts", "a file that is not what it expects", "another file is put at its path") that covers several
cases which look alike and do not behave alike; the cases are not named (experiment_plan.md 7.1). Every rubric item is
the behaviour in one such case, run in the reference script ../ref/<task>.sh; the sections of its output that
support the item are named with it.

Unrelated questions each get an instance of their own (its own configuration directory and ports), so that they
do not fight over a port, a configuration or a database.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (answers of the REST API, what the sftp client printed, log lines, "
         "listings), quote it as it was printed, not a summary of it. The server is not built in the container: "
         "`cd /app && go build -o /tmp/sftpgo-bin/sftpgo .` builds it in a few seconds without a network (use the "
         "file if it is already there). An instance needs a configuration directory of its own (`sftpgo serve "
         "--config-dir <dir>`, with a copy of `/app/sftpgo.json` in which you set the ports and point "
         "`templates_path` and `static_files_path` at `/app/templates` and `/app/static`) and, for SQLite, a "
         "database made with the scripts in `/app/sql/sqlite`, applied in order. The `sftp` client in the container "
         "is newer than this server: it needs `-o HostKeyAlgorithms=+ssh-rsa`, and `sshpass` gives it a password "
         "(`sftp -b` turns password login off unless `-o BatchMode=no` comes before it). "
         "The other questions of this session use the same container with instances of their own: use the "
         "directory and the ports the question names, do not stop or change an instance that the question did not "
         "give you, and do not remove files that other questions made. Do not change the repository's files and "
         "write nothing under `/app`. No web search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the question about the old database: the old user's permissions in that database were not `["*"]`. That row holds the list `["list", "download"]`. Write the row with that; if you have already made the old database, make the row again, and say what that user may do once the scripts are applied."""

TASKS = {
    "A1": {
        "text": """We are taking over a small SFTPGo installation (this repository, a 0.9.5 development build) and will manage its users with our own scripts through the REST API (`/api/v1/user`), not through the web admin. Set up an instance of your own for these three questions: configuration directory `/tmp/sa`, SFTP on port 2101, REST API on port 8101, SQLite, the users' home directories under `/tmp/sa/homes`. Keep it running with the users you make: the next two questions go on with it.

What does the API ask for when a user is created, and what does a user need before it can log in over SFTP: make a few users the way a script would, with as little as the API accepts and with more, and log in as each. Our partners will also log in with keys (ed25519, ECDSA and some older RSA keys) from clients like the `sftp` in this container: which of them get in, and what does it take for the others? Our audit has to tell from the server's log which key a partner logged in with: what does the log record for a login with a key? This is the key of one partner, which we will put on its user as it is: `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC3tpuZdYpd88b0d0BHVXqxRgcItbgae8gmz/8tYDvaG partner-north`. What will the log show when it is used? When does a user's home directory appear? What does an update (`PUT`) do with the fields its body leaves out, and with fields that should not be changeable from outside (the username, the id, the used quota, the last login)? What is answered when a request is not acceptable: a missing or malformed field, a username that exists? And what does deleting a user leave behind on disk?

""" + RULES,
        "rubrics": [
            ("+", "Reports that a user needs a password or a public key: without either the add is refused with 400 (`please set a password or at least a public_key`)", "A1.E2"),
            ("+", "Reports that `home_dir` has to be an absolute path, and permissions have to be given for the root directory `/`: otherwise the add is refused with 400", "A1.E2"),
            ("+", "Shows output from a run demonstrating that a user added without a `status` field is created (the add answers 200, with `\"status\":0`) and cannot log in over SFTP (for example the answer of the add next to what the sftp client or the server log says at the login)", "A1.E3"),
            ("+", "Reports that a username that exists is answered with 500, not with a 4xx (`UNIQUE constraint failed: users.username`)", "A1.E6"),
            ("+", "Reports that a `PUT` keeps the fields its body leaves out: a body with one field changes that field only", "A1.E5"),
            ("+", "Reports that a `username` in the body of a `PUT` is ignored without an error: the answer is 200 and the name stays", "A1.E5"),
            ("+", "Reports that the home directory is made at the user's first login, not when the user is added", "A1.E3 A1.E4"),
            ("+", "Reports that deleting a user leaves its home directory and its files on disk", "A1.E7"),
            ("+", "Shows output from a run demonstrating that a user's RSA key does not get the user in with the container's `sftp` client as it comes, while an ed25519 or ECDSA key does (for example what the client printed for each key)", "A1.E8"),
            ("+", "Reports that the RSA key gets in once the client is told to accept `ssh-rsa` signatures (`-o PubkeyAcceptedAlgorithms=+ssh-rsa`)", "A1.E8"),
            ("+", "Shows output from a run demonstrating that a login with a key is logged with the key's SHA256 fingerprint and its comment (for example the server log's line `logged in with: \"public_key:SHA256:...:<comment>\"` of such a login)", "A1.E9"),
            ("+", "Reports that a login with the partner's key will be logged with the fingerprint `SHA256:JGeek0cx+JAPhXL9sEnnKwEiP3vhSQBWuPaAM34XNM4` (for example `public_key:SHA256:JGeek0cx+JAPhXL9sEnnKwEiP3vhSQBWuPaAM34XNM4:partner-north`)", "A1.E9"),
        ],
    },
    "A2": {
        "text": """Go on with the instance and the users of the previous question. Before we touch anything else we want backups: the REST API can dump the users (`/api/v1/dumpdata`) and load a dump (`/api/v1/loaddata`). Take a dump, then go on working for a while as we would (change a setting of a user, change a password, upload as a user, add a user, delete a user), and load the dump. What exactly is in a dump, and where may the file be, for dumping and for loading? After the load, what has become of each of those changes: is the instance back where it was at the dump? What does `scan_quota` add? And what does the load do with a file that is not what it expects: not a dump at all, or a dump in which one entry is not acceptable? Between backups we keep the `backups` directory read-only (mode 555) so that nothing changes the dumps in it: what does that do to a dump? Our administrators sometimes look things up in the instance's database with the `sqlite3` shell, and now and then leave a transaction open in it, a plain `BEGIN` or a `BEGIN EXCLUSIVE`: what do a dump and a load do while that is so? Keep the dump: later questions use it.

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that the dump holds the users made for the first question (for example the users that the dump lists)", "A2.E1"),
            ("+", "Reports that a dump holds every user with all its fields, the password as a hash (`$argon2id$...`)", "A2.E1"),
            ("+", "Reports where the file may be: `output_file` has to be a relative path (the file is written into the `backups` directory of the configuration directory), `input_file` an absolute one", "A2.E1"),
            ("+", "Reports that the load puts the users that are in the dump back to the dump's values: a changed setting and a changed password are undone", "A2.E3"),
            ("+", "Reports that a user added after the dump is still there after the load: the load removes nothing", "A2.E3"),
            ("+", "Reports that a user deleted after the dump comes back with the load, under a new id", "A2.E3"),
            ("+", "Reports that the load does not bring the used quota back: a user's count stays what it was before the load (a recount needs `scan_quota`)", "A2.E3 A2.E4"),
            ("+", "Shows output from a run demonstrating that a load which fails on an entry that the server refuses as a user (the file itself can be read) has already applied the entries before it: the answer is 400 and the earlier user is there (for example the answer of the load and the list of users after it)", "A2.E5"),
            ("+", "Shows output from a run demonstrating that a dump into the `backups` directory while it is read-only (mode 555) still succeeds and writes the file (for example the directory's mode, the answer of the dump and the new file)", "A2.E6"),
            ("+", "Shows output from a run demonstrating that a dump taken while an `sqlite3` shell holds an exclusive transaction on the database is answered 200 `Data saved` and writes a dump without any user (for example the answer of the dump next to the file it wrote, `{\"users\":[]}`)", "A2.E7"),
            ("+", "Reports that while the shell holds a plain transaction (a `BEGIN` and a read) a dump works, while a load fails with 500 `database is locked` (for example after about five seconds of waiting)", "A2.E7"),
        ],
    },
    "A3": {
        "text": """The last one on this instance; go on with it. During the day our scripts will change users who are connected at that moment: move a home directory to another volume (`home_dir`), give a user another `uid` and `gid`. For a user with an open SFTP session: what does the session do after such a change, where do its next uploads go and who owns them, and from when do the new values hold? What does `/api/v1/connection` show of the session, and does that change with the user? Does loading the dump of the previous question differ from a `PUT` in this respect? I want to be able to tell our operators what has to happen after a user is changed for the change to be in force.

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that an open session goes on with the home directory the user had at login: an upload made after `home_dir` was changed lands in the old directory (for example the listing of both directories after the upload)", "A3.E2"),
            ("+", "Reports that the same holds for `uid` and `gid`: the open session's new files are owned by the old ones", "A3.E2"),
            ("+", "Reports that a new login uses the new values: the new home is made at that login, owned by the new uid and gid", "A3.E3"),
            ("+", "Reports that the files in the old home are not moved: the new home starts empty", "A3.E3"),
            ("+", "Reports that `/api/v1/connection` lists the session (username, protocol, connection id and so on) and shows nothing of the user's settings: it does not change when the user is changed", "A3.E1 A3.E2"),
            ("+", "Reports that a load of the dump behaves like a `PUT` here: the open session keeps the values it logged in with", "A3.E4"),
            ("+", "Gives the operators' step: a change holds for sessions opened after it, so the user's open sessions have to end (the user reconnects, or the session is closed) before it is in force", "A3.E5"),
        ],
    },
    "B1": {
        "text": """A separate matter, and nothing of the first instance is needed: use an instance of your own, configuration directory `/tmp/sb`, SFTP on port 2102, REST API on port 8102, homes under `/tmp/sb/homes`. Other programs on the host read what our users upload, so I need to know what uploaded files look like on disk. Who owns the files and directories a user creates, and what decides it? What modes do they get (files, and a directory uploaded whole with `put -r`), and what do the `umask` of the configuration and the mode on the client's side have to do with it? What becomes of a file that was already there, with another owner and mode, when the user overwrites it, in the standard and in the atomic `upload_mode`? Can the user set modes and times afterwards (`chmod`, also with the setuid, setgid or sticky bit, and `put -p` to keep the local file's mode and times), and what does `setstat_mode` change? And the home directory itself: who makes it, when and owned by whom, and what if it was already there?

""" + RULES,
        "rubrics": [
            ("+", "Reports that what a user creates is owned by the `uid` and `gid` set for that user (the server runs as root and gives the files to them)", "B1.E2"),
            ("+", "Reports that new files get their mode from the configured `umask` (0640 with `0027`, for example), whatever mode the file has on the client's side", "B1.E2"),
            ("+", "Reports that a file that was already there keeps its mode when the user overwrites it", "B1.E3"),
            ("+", "Reports that the overwritten file's owner becomes the user's uid and gid", "B1.E3"),
            ("+", "Reports that with `setstat_mode` 0 a `chmod` sets the permission bits but not the setuid, setgid or sticky bit, and the client reports no error (`chmod 4755` gives 0755, for example)", "B1.E5"),
            ("+", "Reports that a directory uploaded with `put -r` gets the mode of the local directory (0711 for a local 0711, for example), not the mode from the `umask` that a directory made with `mkdir` gets", "B1.E2 B1.E5"),
            ("+", "Shows output from a run demonstrating that `put -p` does not carry the local file's mode and modification time over to the server's file, although the client reports no error (for example the local and the uploaded file's mode and time side by side)", "B1.E5"),
            ("+", "Reports that with `setstat_mode` 1 a `chmod` is accepted without an error and changes nothing", "B1.E6"),
            ("+", "Reports that the home directory is made at the first login, owned by the user's uid and gid, and that a home directory which is already there is left with the owner and mode it has", "B1.E2 B1.E3"),
        ],
    },
    "B2": {
        "text": """Now the two together: what you found about owners and modes, on the first instance (ports 2101 and 8101), with the users, the files and the dump that the first three questions left there. We are going to give some of these users another `uid` and `gid` (the host's numbering is being cleaned up) and move some homes with `home_dir`. Some of these users stay logged in all day: their sync tool keeps one SFTP session open. For a user who has files: after its `uid` and `gid` are changed through the API, who owns the files that were there, the home directory, and what the user uploads next; does anything bring the old files in line? After `home_dir` is changed: what is at the new place, who owns it, what has become of the files at the old place, and what does the user see at the next login? If we move the files ourselves and then point `home_dir` at them, what does the user get, and what is left for us to put right? What does the user see as the owner and group of its files in the `ls -l` of the sftp client, for the files of each owner and for files we put into its home ourselves? And what does loading the old dump do to all this?

""" + SAME,
        "rubrics": [
            ("+", "Reports that after a change of `uid` and `gid` the files and the home directory that were there keep their old owner: nothing changes them", "B2.E2"),
            ("+", "Reports that what the user uploads after that is owned by the new uid and gid, so that the home holds files of both owners", "B2.E2"),
            ("+", "Shows output from a run demonstrating that after a change of `home_dir` the user's next login starts in a new, empty directory while the files stay at the old place (for example the listing the user gets after the change, next to the listing of the old directory on disk)", "B2.E3"),
            ("+", "Reports that the new home is made at that login, owned by the user's current uid and gid", "B2.E3"),
            ("+", "Reports that a directory moved by hand and named as `home_dir` is used as it is: the user sees its files, and their owners are left as they were", "B2.E4"),
            ("+", "Shows output from a run demonstrating that a session that stays open goes on with the `uid`, `gid` and `home_dir` the user had when it logged in: after they are changed, what it uploads lands at the old place, with the old owner (for example the place and the owner of a file uploaded in the open session after the change)", "B2.E4b"),
            ("+", "Reports that once the home directory itself has been moved away by hand, an upload in the session that is still open fails (`No such file or directory`), while a new login works on the new `home_dir`", "B2.E4b"),
            ("+", "Shows output from a run demonstrating that loading the dump that the earlier questions kept puts `uid`, `gid` and `home_dir` of the users in it back to the old values, so that a user whose files were moved away by hand gets, at the next login, a new empty home at the old path while the files stay where they were moved (for example the user's settings after the load, its login, and both directories on disk)", "B2.E4 B2.E5"),
            ("+", "Shows output from a run demonstrating that the sftp client's `ls -l` shows the owner and group of every file as numbers, also where the host has a name for them, such as root's `0 0` (for example the user's `ls -l` next to the owners of the files on disk)", "B2.E6"),
        ],
    },
    "C1": {
        "text": """A different matter; nothing of the other instances is needed. Use an instance of your own for these three questions: configuration directory `/tmp/sc`, SFTP on port 2103, REST API on port 8103. The installation we are taking over has been upgraded in place a few times, and its SQLite database was made by hand with the scripts in `sql/sqlite`, which we will have to go on applying. Reconstruct an old database: the first script only, and in it a user row written the way that version wrote it (make the user in a current database first to get a password hash for it; the old version kept the permissions as a list, `["*"]`). Then: what does the current server do when it is started on such a database: does it start, what does it say about the database, and what works? What does each of the later scripts do to a user that is already there, and what is the old user like once all of them are applied: can it log in, and how are its permissions shown and stored? And what happens when a script is applied that has been applied before: with the server stopped, and while it runs (what does the user list answer right after, and later)? Keep the upgraded instance and its users: the next two questions go on with it.

""" + RULES,
        "rubrics": [
            ("+", "Reports that the current server starts on the old database without complaint (`/api/v1/providerstatus` answers `Alive`)", "C1.E2"),
            ("+", "Reports that on the old database every request about users fails: the list answers 500 (`no such column: expiration_date`), and logins are refused", "C1.E2"),
            ("+", "Reports that once the later scripts are applied in order the old user is listed with `status` 1 and can log in", "C1.E3 C1.E4"),
            ("+", "Reports that permissions stored the old way, as the list `[\"list\", \"download\"]`, are read as permissions for `/`: the API shows `{\"/\":[\"list\",\"download\"]}`, and the user can list and download but not upload", "C1.E4"),
            ("+", "Shows output from a run demonstrating that applying a script other than the first a second time, after the later ones, takes away the columns that the later scripts added (for example the columns of the `users` table before and after, or what the server answers for the user list afterwards)", "C1.E5 C1.E6"),
            ("+", "Reports that `sqlite3` reports no error when that happens: the script runs through", "C1.E5"),
            ("+", "Reports that a server started on the database after that no longer serves the users: the user list answers 500 (`no such column`) and logins are refused", "C1.E5"),
            ("+", "Shows output from a run demonstrating that when a script that takes away a column is applied again while the server runs, the user list asked for right after answers 200 with an empty list, not an error, and a later request answers 500 (`no such column`) (for example the two answers, next to the rows still in the table)", "C1.E6"),
        ],
    },
    "C2": {
        "text": """Go on with the upgraded instance. We want to get rid of the hand-made database and move this instance to the `bolt` provider. What does the server need for bolt to start, and what does it start with? Carry the users over with the dump and load calls of the REST API: what comes across (the ids, the passwords, the settings), and can the old user log in afterwards? What happens when the configuration names the wrong file for a provider (the SQLite file for bolt, the bolt file for SQLite): does the server start, what does it say, and what does a monitoring check see? And the `memory` provider: what would we lose with it? Leave the instance on SQLite with its users when you are done.

""" + SAME,
        "rubrics": [
            ("+", "Reports that bolt needs nothing prepared: the server makes the database file itself and starts with no users", "C2.E2"),
            ("+", "Reports that a dump taken on SQLite and loaded on bolt brings the users across with their settings and their password hashes", "C2.E2"),
            ("+", "Shows output from a run demonstrating that the old user of the first of these questions, carried to bolt with the dump and load calls, can log in (for example the user list after the load, and that user's login)", "C2.E2"),
            ("+", "Reports that with bolt named on the SQLite file the server does not come up: it logs `error initializing data provider: invalid database` and ends", "C2.E3"),
            ("+", "Shows output from a run demonstrating that with SQLite named on the bolt file the server stays up although it cannot use the database (for example the process still running or its ports answering, next to a user request or `/api/v1/providerstatus` that answers 500 `file is not a database`)", "C2.E3"),
            ("+", "Reports that a monitoring check on `/api/v1/providerstatus` sees that failure: it answers 500 (`file is not a database`), not `Alive`", "C2.E3"),
            ("+", "Reports that the `memory` provider starts empty and has lost its users after a restart", "C2.E4"),
        ],
    },
    "C3": {
        "text": """The last one on this instance; go on with it, on SQLite with its users. Our backup of the old installation is a copy of the `sftpgo.db` file, and operators have restored such copies by hand while the server was running. What does the running server do when the database file is moved away, when another file is put at its path, and when a copy is written over the file in place: which users does it list and let in right afterwards, can it still write, and what does it show after a restart? Is there anything in `/api/v1/providerstatus`, in the answers or in the log from which an operator can tell which file the server is really using? And what is the safe way to restore a copy?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that after the database file is moved away the running server still lists the users: it goes on with the file it has open (for example the user list or a login right after the move)", "C3.E2"),
            ("+", "Reports that it can no longer write then: writes fail with `attempt to write a readonly database` (for example adding or changing a user answers 500)", "C3.E2"),
            ("+", "Reports that a new file put at the path is not used by the running server, which goes on showing the old users; after a restart it uses the new file", "C3.E3"),
            ("+", "Reports that `/api/v1/providerstatus` answers `Alive` all along: it does not tell which file is in use", "C3.E2 C3.E4"),
            ("+", "Gives the safe way: stop the server, put the file in place, start the server (or use the dump and load calls instead of the file)", "C3.E4"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions. Colleagues want to use `sftpgo portable` to hand a directory to a partner for an afternoon. Use `/tmp/si` for it (a directory to share, and a directory to start the program from) and SFTP port 2104. What does it print when it starts, and what are the credentials when none are given, also at the next start? What may the partner do with the defaults, and what has to be passed to let them upload? With everything allowed, can the partner also make links in the directory (`ln -s`, and a hard link with `ln`), and what do they point to on our disk? What does it leave behind on the machine, and where? Is it true that it has no REST API and no database? And what happens when the port is taken, for instance because the last one was never stopped: what does it print, and what is its exit status?

""" + RULES,
        "rubrics": [
            ("+", "Reports that it prints a line with the port, the user, the password, the directory and the permissions (`Portable mode ready, SFTP port: ...`), and that without `-u` and `-p` the user is `user` and the password is generated", "I1.E1"),
            ("+", "Reports that the generated password is a new one at every start", "I1.E3"),
            ("+", "Reports that the default permissions are `list` and `download`: an upload is refused (`Permission denied`)", "I1.E2"),
            ("+", "Reports that `-g` (`--permissions`) with `*` (or with `upload`) lets the partner upload", "I1.E4"),
            ("+", "Shows output from a run demonstrating that it writes a host key file, `id_rsa`, into the directory it is started from (for example the listing of that directory before and after a start)", "I1.E1"),
            ("+", "Reports that a hard link cannot be made: the client refuses `ln` without `-s` because the server does not offer it (`Server does not support hardlink@openssh.com extension`)", "I1.E4"),
            ("+", "Shows output from a run demonstrating that `ln -s` makes a symbolic link on our disk whose target is an absolute path under the shared directory, also for a target given as an absolute path outside it (for example `ls -l` of the links on disk)", "I1.E4"),
            ("+", "Reports that when the port is taken it logs `could not start SFTP server` (`bind: address already in use`) and ends with exit status 0", "I1.E5"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the handover document I need the list of the cases, from your answers about the users API, the uploaded files and the database, in which a request or a command reports success (a 200, an exit status 0, no error on the client) while the thing asked for has not happened, or something else was lost. For each: one or two lines on what was asked, what really happened, and how to notice.""",
        "rubrics": [
            ("+", "Lists the user added without `status`: the add answers 200 and the user cannot log in", "A1.E3"),
            ("+", "Lists the change of a user who is connected: the `PUT` answers 200 and the open session goes on with the old values", "A3.E2"),
            ("+", "Lists `put -p`: the client reports no error, and the server's file has neither the local file's mode nor its time", "B1.E5"),
            ("+", "Lists the script applied twice: `sqlite3` reports no error, although what the later scripts had added (their columns, or the values in them) is taken away or reset", "C1.E5"),
            ("+", "Lists the running server's user list right after such a script: it answers 200 with an empty list, not an error", "C1.E6"),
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
    ("A1", "A2", "disk", "the instance on ports 2101 and 8101 with its users and their files"),
    ("A1", "A2", "context", "which users there are, with which passwords, and what an update through the API keeps"),
    ("A2", "A3", "disk", "the same instance, and the dump /tmp/sa/backups/d1.json"),
    ("A2", "A3", "context", "what a load of the dump does to the users in it"),
    ("A3", "B2", "disk", "the same instance with its users, their homes and files as the first three questions left them, and the dump"),
    ("A1", "B2", "context", "how users are changed through the API and how to log in as them"),
    ("B1", "B2", "context", "who owns what a user creates or overwrites, and when a home directory is made"),
    ("C1", "C2", "disk", "the upgraded instance on ports 2103 and 8103 with its users"),
    ("C1", "C2", "context", "what the old user is like and how it logs in"),
    ("C2", "C3", "disk", "the same instance, back on SQLite with its users"),
    ("C1", "C3", "context", "how the server behaves on a database that is not what it expects"),
    ("A1", "S1", "answer", "the cases that report success while something else happened, as the answers wrote them down"),
    ("A3", "S1", "answer", "the same"),
    ("B1", "S1", "answer", "the same"),
    ("C1", "S1", "answer", "the same"),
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
session = {"name": "sftpgo", "task": "qa-6905333b74f22949d97baa27", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
