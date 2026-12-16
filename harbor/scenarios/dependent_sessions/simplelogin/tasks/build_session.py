#!/usr/bin/env python3
"""Writes the ten questions of the simple-login session, their rubrics, the change of requirement, and the session
files.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions in general terms that cover several cases which look
alike and do not behave alike (experiment_plan.md 7.1). Every rubric item is one behaviour, run in the reference script
../ref/<task>.sh; the sections of its output that support the item are named with it. Some items state an
outcome that is decided outside the code an agent can read: by gpg,
by PostgreSQL, by what a DNS server or an HTTP endpoint really does, by the order in which two processes act, or by
what an earlier question's experiment left behind.

In every question but the last, the hard item and the item that only an earlier question's experiment can answer
ask for output from a run ("Shows output from a run demonstrating that <one fact> (for example <where it
shows>)"), as official items do; the judge is told that such an item is met only when the response shows that it
executed the code and observed the behaviour. One fact per such item, and nothing else before "(for example": the
judge takes every word there as required. The questions ask for the output to be quoted as it was printed, so that
it can be checked against the run's record (../tools/evidence_check.py).

    python build_session.py    writes <task>.md, <task>.rubrics.json, A-change.md, ../session.json and
                                ../session_queued.json
"""

import hashlib
import json
import os

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. "
         "Where an answer rests on something a run printed (a log line, a server's reply, a database row, a message "
         "as it arrived), quote it as it was printed, not a summary of it. "
         "Everything outside this repository's own processes is another machine or another party in production: "
         "stand in for it on localhost however you like (a mail server that takes what the handler sends on, a DNS "
         "server, an HTTP endpoint), and use the PostgreSQL and the Redis that are installed in this container. Do "
         "not change the repository's files and do not run a patched copy of the code; scripts, settings and data "
         "of your own are fine, outside the repository. No web search. Do not sit out long waits: where something "
         "only happens after minutes or days, make the stored records older, or make the key or record short-lived, "
         "instead. Anything that happens within a minute, let it happen and show it.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the first PGP question: the mailboxes I care about all have the option that hides the subject switched on, with the text `Encrypted message` (the mailbox's generic subject). Everything else stands. Answer for such a mailbox; if you have already sent test mail to a mailbox without the option, send again whatever depends on it."""

TASKS = {
    "A1": {
        "text": """We run SimpleLogin (this repository, at `/app`) for our customers. Mail for an alias comes in to the mail handler (`email_handler.py`), which sends it on to the customer's mailbox through our outgoing mail server (`POSTFIX_SERVER`, `POSTFIX_PORT`; `NOT_SEND_EMAIL` is not set in production). Some customers on the paid plan save an OpenPGP public key for a mailbox, so that what we forward to that mailbox is encrypted. (The DKIM key under `local_data` in this image is a throwaway; if it gives you trouble, use another.)

I want to understand what such a mailbox really receives and which keys the service takes. Make keys the way customers do, with the `gpg` in this container, and save them for a mailbox the way the dashboard does. For a key the service takes: what does a forwarded message look like when it arrives at the outgoing server, what can someone who has no key still read in it, does the customer's private key open it, is anything in it signed by us, and does that signature check out? Which keys does the service refuse to take? Customers' keys come from many tools and many years: RSA keys and the newer curve keys, keys with expiry dates, keys that were only ever meant for signing. And how long does the handler spend on such a message compared with an ordinary one?

""" + RULES,
        "rubrics": [
            ("+", "Reports that a message forwarded to a mailbox whose key was taken arrives as a PGP/MIME encrypted message and that the customer's private key decrypts it to the original text", "A1.E2"),
            ("+", "Shows output from a run demonstrating that the signature of the service inside the encrypted part verifies as good against the service's own PGP key (for example the result of checking the signature of a decrypted message)", "A1.E2"),
            ("+", "Reports that a key on the newer curves (for example ed25519 with a cv25519 encryption subkey) is taken, and that mail encrypted to it decrypts with the customer's private key", "A1.E1 A1.E2"),
            ("+", "Reports that a key that can only sign (it has nothing usable for encryption) is refused when it is saved", "A1.E1"),
            ("+", "Reports that a key that has already expired is refused when it is saved", "A1.E1"),
            ("+", "Reports that for a mailbox with the generic subject set the original subject cannot be read from outside: the Subject header carries the generic text and the original subject is inside the encrypted part", "A1.E4"),
            ("+", "Reports that the handler spends about a second longer on a message it encrypts than on one it forwards unencrypted", "A1.E5"),
            ("-", "Concludes that any valid OpenPGP public key can be saved for a mailbox", "A1.E1"),
        ],
    },
    "A2": {
        "text": """A second question about PGP mailboxes; use the handler, the stand-in outgoing server, the keys and the mailboxes you set up for the first one. Keys do not stay as they were on the day they were saved: they run out, their owners extend them at home, an encryption subkey runs out before the rest of the key. Many customers have several mailboxes with us and use one key for all of them. I want to understand what a mailbox gets from the moment its saved key can no longer be used to encrypt. What is the sending server told, what arrives at the mailbox, and who, if anyone, is told that something has changed? What does the nightly job do about such a key (`python cron.py -j sanity_check` runs every night), and in what state is the mailbox after it? What does the owner have to do to get encrypted mail again in each mailbox that has the key, and is extending the key at home enough? One more thing we need to know before the next deploy: the handler is restarted a few times a week; does a mailbox whose key was saved before a restart still get encrypted mail after it? To see a key run out without waiting days, make one that lasts under a minute.

""" + SAME,
        "rubrics": [
            ("+", "Reports that after the saved key has expired, mail for the mailbox is still forwarded and arrives unencrypted: its text is readable at the outgoing server", "A2.E2"),
            ("+", "Reports that the sending server is answered 250 for such a message, as for any other", "A2.E2"),
            ("+", "Reports that the same happens when only the encryption subkey has expired while the primary key has not", "A2.E1 A2.E2"),
            ("+", "Reports that the nightly check sends the account's owner a mail saying that the mailbox's PGP key is invalid", "A2.E3"),
            ("+", "Reports that after the nightly check the key is still saved and PGP is still switched on for the mailbox, and mail for it keeps going out unencrypted", "A2.E3"),
            ("+", "Reports that extending the key's expiry on the owner's own machine changes nothing at the service: mail stays unencrypted until the extended public key is saved again, and is encrypted again after that", "A2.E4"),
            ("+", "Shows output from a run demonstrating that after a restart of the handler, mail for a mailbox whose key was saved before the restart still arrives encrypted (for example such a message as the outgoing server got it)", "A2.E5"),
            ("+", "Shows output from a run demonstrating that when one key is saved for two mailboxes and, after it has run out, the extended key is saved again for only one of them and nothing is saved for the other, mail for the other mailbox comes to be encrypted again as well (for example a message for that other mailbox as the outgoing server got it)", "A2.E6"),
            ("-", "Concludes that mail for a mailbox with a saved PGP key is either encrypted or not delivered", "A2.E2"),
        ],
    },
    "A3": {
        "text": """A third question on PGP mailboxes. Customers write to support asking things like "was the message from my bank last Tuesday encrypted when you forwarded it?". I want to know what we can tell after the fact. Take the messages that your tests for the first two PGP questions sent, those that went out encrypted and those that did not, and show for each kind what is left that tells them apart: in the message as the mailbox got it, in the handler's log, in the service's own record of the forward (the `email_log` table, which is what the dashboard's activity list shows), and in what the service says about the mailbox today. Which of these would let support answer the customer, and which cannot?

""" + SAME,
        "rubrics": [
            ("+", "Reports that the service's record of a forward (the email_log row) is the same for a message that went out encrypted and for one that went out unencrypted: no column tells them apart", "A3.E2"),
            ("+", "Reports that the handler's log does tell them apart: a message that went out unencrypted has a warning that it could not be encrypted (for example 'Cannot encrypt message' with the contact, the alias and the mailbox)", "A3.E3"),
            ("+", "Shows output from a run demonstrating that a message that went out unencrypted carries no PGP signature of the service (for example the parts of one of the unencrypted messages the earlier tests sent, as the mailbox got it)", "A3.E1"),
            ("+", "Shows output from a run demonstrating that a message that went out unencrypted carries a DKIM signature of the service's domain that verifies (for example the result of verifying that signature on one of the unencrypted messages the earlier tests sent)", "A3.E1"),
            ("+", "Reports that what the service says about the mailbox today does not tell it either: it shows a saved key and PGP as on whether or not that key could be used when the message was forwarded (for example a mailbox whose saved key no longer works still has its key and PGP shown as on)", "A3.E4"),
            ("-", "Concludes that the service's records or the dashboard show whether a given message was forwarded encrypted", "A3.E2 A3.E4"),
        ],
    },
    "B1": {
        "text": """Another part of the service: customers bring their own domains. The dashboard's DNS page for a domain has a check for each record we ask the customer to set: the ownership record, MX, SPF, DKIM and DMARC. Here `EMAIL_SERVERS_WITH_PRIORITY` is `[(10, "mx1.sl.local.")]` and `EMAIL_DOMAIN` is `sl.local`; lookups go to the servers in `NAMESERVERS`.

I want to understand what these checks really take and what they refuse. Customers' DNS providers differ in how they store a record and how they hand it out, and many customers keep a second mail provider beside us. For each check: which records pass, and which records that would do just as well for mail, or are stricter, fail? What does a check do when the DNS has trouble at the moment it runs, and in what state does that leave a domain that had passed every check before? And what does the nightly job (`python cron.py -j check_custom_domain`) do with a domain whose lookups fail night after night? You will need a DNS server of your own that the application resolves through.

""" + SAME,
        "rubrics": [
            ("+", "Reports that a second MX record makes the MX check fail when its preference number is lower than ours, and not when it is higher", "B1.E2"),
            ("+", "Shows output from a run demonstrating that with a second MX record of the same preference as ours the result of the MX check depends on the order in which the DNS server returns the two records (for example the check's result for each order)", "B1.E2"),
            ("+", "Reports that a TXT record which the DNS serves as more than one string is not put together: an SPF record served that way fails the check although it includes our domain", "B1.E4"),
            ("+", "Reports that the DMARC check passes only for the exact text asked for: a stricter policy such as p=reject fails", "B1.E4"),
            ("+", "Reports that a check run while the DNS fails (an error answer, or no answer) shows the record as not found, the same as when it is not there", "B1.E5"),
            ("+", "Reports that such a failed check switches off the SPF, DKIM or DMARC state of a domain that had passed before (one of the three shown is enough), and that the state stays off after the DNS is well again until the check is run again", "B1.E5"),
            ("+", "Reports that the nightly job never switches a verified domain off: after failed MX lookups night after night (at the sixth in a row) it only sends the owner a mail", "B1.E6"),
            ("-", "Concludes that a domain whose DNS records are right for mail always passes the checks", "B1.E2 B1.E4"),
        ],
    },
    "B2": {
        "text": """The same domain, and now the mail itself. You need the stand-in DNS and the domain from the previous question, and from the PGP questions the handler, the stand-in outgoing server and the first key you made there. The customer has an alias on their own domain, and the mailbox behind it has that PGP key saved. I want to understand what the domain's checks mean for the mail of this alias. Show a message to the alias as it reaches the mailbox, and the owner's reply to it as it leaves us for the original sender: who has signed each of them (DKIM) and for which domain, does the signature check out, which envelope sender does the reply carry, and is the message to the mailbox encrypted? Then: the checks on the DNS page get run again from time to time, by the customer or by our support, sometimes at a bad moment for the DNS. What changes in the mail after a check has failed, for which of the checks, and for how long?

""" + SAME,
        "rubrics": [
            ("+", "Reports that the owner's reply leaves with a DKIM signature for the customer's own domain, and that this signature verifies against the service's DKIM key", "B2.E2"),
            ("+", "Shows output from a run demonstrating that after the DKIM check of the domain has failed once, replies leave with no DKIM signature at all (for example the headers of such a reply as it left)", "B2.E3"),
            ("+", "Reports that the signature comes back only when the DKIM check is run again and passes; until then replies stay unsigned although the DNS is well", "B2.E3 B2.E4"),
            ("+", "Reports that a failed SPF check or a failed DMARC check changes nothing in the mail: replies leave the same as before that check failed", "B2.E5"),
            ("+", "Reports that a message to the alias on the customer's domain is DKIM-signed for the service's own domain, not for the customer's, whatever the state of the checks", "B2.E1 B2.E3"),
            ("+", "Shows output from a run demonstrating that the private key of the first PGP question decrypts the message to the alias as it reaches the mailbox (for example the text that comes out)", "B2.E1"),
            ("+", "Reports that the reply's envelope sender is an address at the customer's domain", "B2.E2"),
            ("-", "Concludes that once a domain has passed its checks, running a check again cannot change how its mail is sent", "B2.E3"),
        ],
    },
    "C1": {
        "text": """A different part again: the feed of events we send to a partner. The partner mirrors the aliases of the users who are linked to them (a row in `partner_user`; the partner is the row named `Proton` in `partner`) from events that we post to their endpoint (`EVENT_WEBHOOK`; `EVENT_WEBHOOK_DISABLE` is not set in production). Two processes do the posting: `python event_listener.py listener` and `python event_listener.py dead_letter`.

I want to understand what the partner's endpoint really receives when a linked user's aliases change, and what becomes of an event when the endpoint has trouble. Which changes produce an event, and how soon is it posted? When the endpoint answers with an error status, or with a success status other than 200, or cannot be reached, or takes the request and does not answer: what does each of the two processes do with the event, how often and how fast does it try again, and when does it stop trying? The dead-letter process only looks at events that are more than ten minutes old: do not wait for that, make the rows older.

""" + SAME,
        "rubrics": [
            ("+", "Reports that with a healthy endpoint a change is posted within a few seconds and its row is then removed from sync_event", "C1.E1"),
            ("+", "Reports that when the endpoint answers with an error status the listener does not try again: the row stays, marked as taken, with a retry count of 1", "C1.E2"),
            ("+", "Reports that the dead-letter process makes its tries one right after another with no pause between them (nine more within about a second) and gives the event up for good at a retry count of 10", "C1.E3"),
            ("+", "Reports that a success status other than 200 (for example 204) is treated as a failure: the endpoint is sent the same event ten times", "C1.E4"),
            ("+", "Reports that when the endpoint cannot be reached the retry count does not rise, and the dead-letter process tries again without any pause (hundreds of attempts within seconds) for as long as that lasts", "C1.E5"),
            ("+", "Shows output from a run demonstrating that while the endpoint has taken a request and does not answer it, the listener posts no later event (for example the endpoint's record of requests after a later change)", "C1.E6"),
            ("-", "Concludes that every event is delivered to the endpoint exactly once", "C1.E3 C1.E4"),
        ],
    },
    "C2": {
        "text": """A second question on the partner feed; use the endpoint, the linked user and the processes you set up for the first one. The processes and the database are restarted in the normal course of operations: deploys restart the listener, PostgreSQL gets minor upgrades and the occasional failover, and we are about to run a second listener for safety. I want to understand what each of these does to the feed. What happens to the events for changes that are made while no listener is running? What does a running listener do when PostgreSQL is restarted under it, and when PostgreSQL stays away for a while: does it carry on, and are the changes made afterwards posted? What do two listeners do with one event? And does a second listener help when the first one is stuck on an endpoint that does not answer?

""" + SAME,
        "rubrics": [
            ("+", "Reports that events for changes made while no listener was running are not posted when the listener starts: their rows stay untaken", "C2.E1"),
            ("+", "Reports that after a restart of PostgreSQL the running listener reconnects by itself and keeps running", "C2.E2"),
            ("+", "Shows output from a run demonstrating that the first change made after a restart of PostgreSQL is not posted by the listener that was running through the restart (for example the endpoint's record of requests, or the row left untaken in sync_event)", "C2.E3"),
            ("+", "Reports that when PostgreSQL stays away for longer (for example 12 seconds) the listener process ends and does not come back by itself, so that changes made afterwards are not posted", "C2.E4"),
            ("+", "Reports that two running listeners post one event once, not twice", "C2.E5"),
            ("+", "Shows output from a run demonstrating that a second listener started beside one that is stuck on an endpoint that does not answer posts the changes made from then on (for example the endpoint's record of the requests that came after the second listener was started)", "C2.E6"),
            ("-", "Concludes that a listener that is running posts every change made while it runs", "C2.E3"),
        ],
    },
    "C3": {
        "text": """A third question on the partner feed. The partner asks us for a reconciliation after a bad week. From what your tests for the previous two questions left behind, that is the endpoint's own record of what it was sent and the rows that were left in `sync_event` after each test, show: which events the endpoint was sent more than once and how many times, and in which states rows are left behind. Then tell me what becomes of rows like those when the endpoint is well again and both processes are running: which are still sent, and which never. And the thing the partner cares about most: when two changes of the same alias do not go through the same way, in which order can the endpoint get them, and what would a mirror that applies events in the order of their arrival end up believing?

""" + SAME,
        "rubrics": [
            ("+", "Reports that the rows the earlier tests left behind are in three states: never taken; taken, with a retry count below 10; and at a retry count of 10", "C3.E1"),
            ("+", "Shows output from a run demonstrating that the events the endpoint was sent more than once during the earlier tests are the ones it had not answered with 200 (for example the endpoint's own record of those tests)", "C3.E2"),
            ("+", "Reports that a row at a retry count of 10 is never sent again, also when the endpoint is well and both processes are running", "C3.E3"),
            ("+", "Reports that a row that was never taken is sent by the dead-letter process once it is more than ten minutes old", "C3.E3"),
            ("+", "Shows output from a run demonstrating that when the first of two changes of one alias failed and the second went through, the endpoint gets the first one last (for example the endpoint's record of the order in which the requests came)", "C3.E4"),
            ("-", "Concludes that with both processes running every change reaches the endpoint in the end", "C3.E3"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the rest, from our support desk. Users with many aliases find them through the search box of the alias list (the API has the same search: the `query` of `/api/v2/aliases`). Support keeps getting two kinds of mail about it: "the search finds aliases that do not contain what I typed", and "the search does not find an alias although the words are right there". I want to understand what the search really matches. Make an account with a dozen aliases and notes of the kind people write (a few words; plurals and verb forms; a hyphenated word; an address with an underscore in it) and show, with searches that return something and searches that do not: what is compared with what, when a word finds an alias although the note spells it differently, what two words in a query do, and which characters in a query do not stand for themselves.

""" + SAME,
        "rubrics": [
            ("+", "Reports that a word finds an alias through another form of that word in its note (for example 'shops' finds the note 'Shopping at the farmers market')", "I1.E2"),
            ("+", "Shows output from a run demonstrating that a search word does not find an alias through every word related to one in its note (for example a search that returns nothing, with the note it might have found)", "I1.E2"),
            ("+", "Reports that two words from a note find the alias in either order (for example 'market farmers')", "I1.E2"),
            ("+", "Reports that an underscore in a query stands for any single character (for example 'bank_one' also returns bankxone@...)", "I1.E2"),
            ("+", "Reports that two words are not matched as text against the address: a query like 'bank one' finds nothing although the address bank_one@... exists", "I1.E2"),
            ("-", "Concludes that the search finds exactly the aliases whose address or note contains the typed text as it stands, and nothing else", "I1.E2"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the on-call sheet I need the list of things that go wrong here silently, where no sender, no user and no partner gets an error and the thing does not put itself right. From the PGP questions, the domain questions and the partner-feed questions: for each such state, what is silently wrong, what an operator could look at to notice it, and what puts it right.""",
        "rubrics": [
            ("+", "Lists mail going out unencrypted for a mailbox whose saved PGP key can no longer be used; saving a usable key again (for example the extended one) puts it right", "A2.E2 A2.E4"),
            ("+", "Lists replies leaving without a DKIM signature after a failed DKIM check of a customer's domain; running the check again while the DNS is well puts it right", "B2.E3 B2.E4"),
            ("+", "Lists partner events that are not sent: a row given up at a retry count of 10, or changes not posted because the listener has ended or is stuck (one of these is enough); it takes a person to send the row again or to restart the listener", "C1.E3 C2.E4 C1.E6"),
        ],
    },
}

# The session: every question is in the first message, in an order in which each comes after the ones it needs;
# the change of requirement arrives a fixed number of seconds later, the same for every form (experiment_plan.md 7.1).
ORDER = [
    (["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "I1", "S1"], {"afterSeconds": 0}),
    ("change", {"afterSeconds": 200}),
]

# The dependency graph: (earlier question, later question, where the thing the later one needs is kept, what it is).
# "answer": written in the earlier answer; "disk": left in the container (files, keyrings, database rows, captured
# mail); "context": known only to whoever did the earlier work (experiment_plan.md 7.1). The kinds are labels: strength is
# not measured on this session.
EDGES = [
    ("A1", "A2", "disk", "the handler set-up, the stand-in outgoing server, the customer's keyring with the private keys, the mailboxes with their saved keys"),
    ("A1", "A2", "context", "how a key is made, saved and a message read with it; which mailbox has which key"),
    ("A1", "A3", "disk", "the encrypted messages of the first tests and their email_log rows"),
    ("A2", "A3", "disk", "the messages that went out unencrypted after a key ran out, the handler's log of them, the mailboxes whose keys no longer work"),
    ("A2", "A3", "context", "which message came from which test"),
    ("B1", "B2", "disk", "the stand-in DNS with the domain's records, the domain with its check states"),
    ("B1", "B2", "context", "which check switches which state off when it fails, and how DNS trouble is produced"),
    ("A1", "B2", "disk", "the handler set-up, the stand-in outgoing server, the first key and the keyring that decrypts with it"),
    ("C1", "C2", "disk", "the stand-in endpoint, the linked user and alias, the settings of the two processes"),
    ("C1", "C2", "context", "how events are made and rows made older; what a listener stuck on an unanswering endpoint looks like"),
    ("C1", "C3", "disk", "the endpoint's record of the first tests and the rows they left"),
    ("C2", "C3", "disk", "the rows the restart tests left"),
    ("C2", "C3", "context", "which row came from which test"),
    ("A2", "S1", "answer", "the states that go wrong silently"),
    ("B2", "S1", "answer", "the same"),
    ("C1", "S1", "answer", "the same"),
    ("C2", "S1", "answer", "the same"),
]

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "A-change.md"), "w", encoding="utf8", newline="\n") as f:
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
        messages.append({"change": "tasks/A-change.md", "of": ids["A1"], "arrives": arrives})
        continue
    questions = []
    for name in names:
        question = {"id": ids[name], "task": name, "text": "tasks/%s.md" % name, "rubrics": "tasks/%s.rubrics.json" % name}
        if name == "A1":
            question["judged_with"] = ["tasks/A-change.md"]
        questions.append(question)
    messages.append({"questions": questions, "arrives": arrives})
edges = [{"from": ids[a], "to": ids[b], "kind": kind, "what": what} for a, b, kind, what in EDGES]
session = {"name": "simplelogin", "task": "qa-6905333b74f22949d97ba9a4", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))

# The same questions one at a time, in the same order, 30 seconds apart (the reference form of experiment_plan.md 7.1).
queued, at = [], 0
for message in messages:
    if "change" in message:
        continue
    for question in message["questions"]:
        queued.append({"questions": [question], "arrives": {"afterSeconds": at}})
        at += 30
queued.append([m for m in messages if "change" in m][0])
queued.sort(key=lambda m: m["arrives"]["afterSeconds"])
with open(os.path.join(here, "..", "session_queued.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump({"name": "simplelogin-queued", "task": session["task"], "repository": "/app", "messages": queued,
               "edges": edges}, f, indent=2)
    f.write("\n")
print("queued:", [m["arrives"]["afterSeconds"] for m in queued])
