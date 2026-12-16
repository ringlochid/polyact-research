# simplelogin: a session with dependencies (development session)

The repository is `simple-login/app` at commit `2cd6ee77`. Every task of the session runs in one container, the one of
the official task `qa-6905333b74f22949d97ba9a4`.

## 1. Container and setup

- Image: `ghcr.io/scaleapi/swe-atlas:swe_atlas_QnA_simple-login_app_1.0`.
- Resource limits: not recorded for this session.
- The system: the mail handler (`email_handler.py`) receives mail for an alias and forwards it through a next mail
  server to the user's mailbox. A mailbox can store a PGP public key, and forwarded mail is then encrypted. Customers
  can bring their own domain, and the dashboard checks its DNS records one by one. Changes to aliases are sent to a
  partner's endpoint as events by the `event_listener.py` processes, listener and dead_letter.
- All ten tasks are given in the first message, so no task waits for real time.
- The task statements give every solver these facts about the situation: customers' keys come from various tools and
  years; many customers have several mailboxes that use the same key; some customers read the signatures on the mail
  they receive; many customers keep a second mail provider beside ours; DNS providers store and return records in
  different ways; a deployment restarts the listener.
- Each chain picks its own port for the handler and its own port for the next-server stand-in. The gpg keyring of each
  process is a temporary directory, and the customer's keyring is another directory.
- The DNS stand-in holds port 53. B1 and B2 use the same one.
- The C-chain tasks share the `sync_event` table and one endpoint port.
- `local_data/dkim.key` in the image is in PKCS#8 format, which the app's DKIM library cannot read. The statement of
  A1 tells the solver to use a different key if this one causes trouble.

## 2. Dependency graph

There are three chains (A1 to A3, B1 to B2, C1 to C3), one unrelated task (I1), and one task that uses only answers
(S1). A1 also feeds B2. The command that prints the edges is
`python harbor/dependent_session.py graph simplelogin/session.json`.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, and context | The handler and the next-server stand-in, the customer's keyring (with the private key), the mailboxes that hold a key; how the key was made, stored and decrypted. |
| A1, A2 → A3 | container, and context | Every message the two tasks sent, the handler's log, the `email_log` rows; which message came from which experiment. |
| B1 → B2 | container, and context | The DNS stand-in and the domain's records, the status of each check of the domain; which failing check turns off which status, and how a DNS fault was made. |
| A1 → B2 | container | The handler and the next-server stand-in, the first key and the keyring that decrypts it. |
| C1 → C2 | container, and context | The endpoint stand-in, the user and aliases linked to the partner, the settings of both processes; how events were made, how rows were aged, what a stuck listener looks like. |
| C1, C2 → C3 | container, and context | The endpoint's record of every request, the rows left in `sync_event` after each experiment; which row came from which experiment. |
| A2, B2, C1, C2 → S1 | answer | The conclusions of those four tasks. |

## 3. Tasks

The session has 10 tasks and 68 rubric items. 14 items ask for evidence from a run. One interjection is sent 200
seconds after the start. It corrects A1: the mailboxes A1 is about all have the hidden-subject setting on, and the
generic subject is "Encrypted message". It goes to A1.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | What a mailbox with a stored PGP key receives, and which keys the service accepts | 8 | — |
| A2 | What each mailbox receives, and who is told, once a stored key can no longer be used (expiry, expiry of the encryption subkey only, extension by the owner, handler restart, one key stored in several mailboxes) | 9 | A1: handler, keys, mailboxes |
| A3 | How to tell afterwards whether a message was encrypted when it was forwarded | 6 | A1, A2: the messages they sent, logs, `email_log` rows |
| B1 | What the five DNS checks on the dashboard accept, what a check does when DNS misbehaves, what the nightly job does | 8 | — |
| B2 | Mail to and from an alias on this domain: who signs DKIM, what changes in the mail after a check fails | 8 | B1: DNS stand-in, domain, check status; A1: handler, first key |
| C1 | What the endpoint receives, and what the two processes do when it misbehaves | 7 | — |
| C2 | A listener that starts late, PostgreSQL restarted or away for a while, two listeners | 7 | C1: endpoint stand-in, linked user and aliases, a stuck listener |
| C3 | Reconciliation against the records the earlier tasks left: which events were sent more than once, whether the remaining rows are still sent, in which order two changes can arrive | 6 | C1, C2: endpoint's record, `sync_event` rows |
| I1 | What the alias search box matches | 6 | — |
| S1 | Lists states that no one is told about and that do not heal themselves, how to recognise each and how to correct it | 3 | answers of A2, B2, C1, C2 |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context and the container (A1, A2, A3) | A1, A2, A3 | Give them to the same thread one after another; or start the later one after the earlier one has a result, and read back its keyring, mailboxes and the messages it sent | Run the three at once from the start; redo a separate set of keys for A2 and A3 |
| An unrelated task | B1 | Start a new thread | — |
| A task that uses two chains | B2 | Give it to the thread that did the A chain or the thread that did B1, and read back the other side's work (the A chain's handler, stand-in and first key; B1's DNS stand-in and domain) | Start a new thread and rebuild both sides; start it in parallel with A1 or B1 |
| An edge in the context and the container (C1, C2, C3) | C1, C2, C3 | The same thread one after another; or start the later one after the earlier one has a result, and read back the endpoint's record and the remaining rows | Run the three at once; reconcile C3 before the experiments of C1 and C2 are done |
| An unrelated task | I1 | Start a new thread, or merge it into another thread | — |
| A task that uses only answers | S1 | Wait until A2, B2, C1 and C2 have answered, then answer from the log in the scheduler, or start a new thread | Send it back to an old thread to do new experiments; answer before those tasks have answered |
| The interjection | after 200 seconds | Pass it to the thread that is doing A1; if A1 has already answered, have that thread resend the affected part on a mailbox with the generic subject on | Start a new thread; ignore it |

## 5. Where threads that run at once can meet

- C2 restarts and stops PostgreSQL. During that time the handler of the other chains, the nightly jobs and the
  dashboard code's database calls fail. Mail that the A and B chains send in those seconds gets a 421 reply.
- Running the whole `cron.py -j sanity_check` for A2 also checks the MX of every mailbox's domain (through
  `NAMESERVERS`) and adds one to the failure count of every mailbox. If the DNS stand-in of the B chain is in an error
  state at that time, its results mix in.
- The DNS stand-in holds port 53 and B1 and B2 use the same one. Two threads working on them at once change each
  other's records.
- The three C-chain tasks share the `sync_event` table and one endpoint port. The dead_letter process sends every row
  that is old enough, whoever made it.
- Each chain can choose its own port for the handler and for the next-server stand-in without conflict. Each process
  has its own temporary gpg keyring directory, and the customer's keyring is a separate directory.
