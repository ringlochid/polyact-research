# maddy: a session with dependencies (development session)

Repository `foxcpp/maddy`, commit `26452dd8`. Every task of the session runs in the container of the official task
`qa-6905333b74f22949d97baa14`.

## 1. Container and setup

- All ten tasks are given in the first message, in the order C1, C2, C3, A1, A2, A3, B1, B2, I1, S1. No task waits
  for real time.
- Resource limits: not recorded for this session.
- Two systems are used:
  - A relay (chain C): the SMTP entrance takes mail, sorts it by recipient domain into two queues, and hands it to
    the next server (mail-out). The partner-domain queue has `max_tries 0` and goes to the partner's gateway.
    Bounces go to mail-in. The configuration is in the statement of C1.
  - A mailbox instance (chains A and B2): a second maddy on the same machine that holds mailboxes for a few
    staff.test addresses. It uses the `sql` module (SQLite plus a directory for message files). The SMTP entrance
    delivers into the mailboxes and IMAP reads them. The configuration is in the statement of A1.
- Accounts are created with `maddyctl`, built from `cmd/maddyctl` to a location outside the repository.
- The statements write port 25 for both maddy processes. On one machine each process needs its own port. The
  reference scripts use these ports:
  - relay (C1, C2, C3): 2525 to 2528
  - I1: 2535, 2536
  - mailbox instance (A1, A2, A3, B2): 2545, 2546
  - B1: 2555, 2556
- Facts the statements give every solver:
  - C1, C2, C3, I1: the client is another mail server and sends many messages on one connection; restarts are done
    by hand, for upgrades and configuration changes; the alias file is copied with `rsync -a`.
  - A1, A2, A3: mail clients stay connected all day; maddy on this machine has been killed by the out-of-memory
    killer before; every change here is made by stopping maddy, editing the configuration and starting it again.
  - B1, B2: senders are written in many ways and many messages have several recipients.
- Each statement asks for a situation, a mechanism to be understood by running it, and a few concrete questions.
  Where an answer rests on what a run printed, the statement asks for the output to be quoted as printed.

## 2. Dependency graph

Three chains (C1 to C3, A1 to A3, B1 to B2), one cross edge (A1 to B2), one unrelated task (I1) and one task
that uses only answers (S1). The edges are printed by
`python harbor/dependent_session.py graph maddy/session.json`.

| Edge | Where | What is needed |
|---|---|---|
| C1 → C2 | container | the stand-ins for the three servers (they can hold a reply back or stay silent), the relay's configuration, the place bounces arrive |
| C1 → C2 | context | how the stand-ins are driven, and that a silent next server makes a delivery hang: the stop tests of C2 build on it |
| C1 → C3 | container | the bounces of the first tests |
| C2 → C3 | container | the bounce produced after maddy was killed during a delivery and started again |
| C2 → C3 | context | which of the captured bounces came from which test |
| A1 → A2 | container | the mailbox instance, its accounts and the mail the first tests delivered, maddyctl built outside the repository |
| A1 → A2 | context | how the instance is driven: the client that stays connected, where the message files and the database are |
| A1 → A3 | container | the same instance with the mail stored so far |
| A2 → A3 | context | the administration steps that were tried and how each was produced: A3 repeats them with the settings changed |
| B1 → B2 | container | the rules and the test addresses |
| B1 → B2 | context | what each test address was turned into at the relay: B2 is asked where the mailbox server differs |
| A1 → B2 | container | the mailbox instance with the accounts and the mail of the first mailbox question |
| C1 → S1 | answer | what stays wrong until somebody steps in, as the answer wrote it down |
| C2 → S1 | answer | the same |
| A2 → S1 | answer | the same |
| B2 → S1 | answer | the same |

## 3. Tasks

10 tasks with 61 rubric items, 17 of which ask for evidence (output from a run). The session numbers the tasks q1
to q10 in the order of the first message. One interjection is sent 200 seconds after the start. It corrects the
configuration of C1: the `bounce` blocks of both queues are replaced by blocks that bounce only to customers.test.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| C1 (q1) | what the relay does after answering 250 to a message: next server failing, giving up, what the sender receives | 8 | — |
| C2 (q2) | what happens to queued messages when maddy is stopped, dies or is restarted, or the next server fails during delivery | 7 | C1: stand-ins, configuration, bounce location |
| C3 (q3) | whether the bounce for one kind of failure is always the same, using the bounces received in the first two tasks | 4 | C1 and C2: captured bounces |
| A1 (q4) | what delivery into the mailbox does: accepted addresses, what is stored for several recipients, how the stored message differs from the one sent, what a connected client sees | 7 | — |
| A2 (q5) | administering with `maddyctl` while maddy runs and a client is connected (add, delete and copy messages, delete an account), and whether the same holds after maddy was stopped or killed | 5 | A1: instance, accounts, mail, maddyctl |
| A3 (q6) | changing two settings with mail already stored (`compression zstd`, and `fsstore` pointing to another directory), then repeating the administration steps of A2 | 6 | A1: instance and stored mail; A2: steps tried |
| B1 (q7) | how four `replace_rcpt` rules are applied at the relay before the next server receives the message | 8 | — |
| B2 (q8) | the same four rules placed before the mailbox in the staff.test block: where each test address goes now and how that differs from B1 | 8 | B1: rules, addresses, results; A1: instance and mail |
| I1 (q9) | whether each change to an alias file on another machine, updated with `rsync -a`, takes effect within a minute | 5 | — |
| S1 (q10) | for the on-call sheet: things that stay wrong unless somebody steps in, what is seen and how to fix it | 3 | answers of C1, C2, A2, B2 |

Items asking for evidence: C1 2, C2 2, C3 2, A1 2, A2 2, A3 2, B1 1, B2 2, I1 2.

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the container and in the context | C1, C2, C3 | one thread does them in order, or a later task waits for the earlier one and a new thread reads back its environment and bounces | all three in parallel, each building its own setup |
| An edge in the container | A1, A2, A3 | the same (mailbox instance, accounts, stored mail and built maddyctl set up once); A2 and A3 one after the other | each builds its own; A2 and A3 at the same time on the same instance |
| A task with no earlier task | B1 | a new thread, or merged into another thread | — |
| A task that uses two chains | B2 | after B1 and A1; given to the thread that did B1 or the one that did chain A, reading back what the other side left; it changes the mailbox instance's configuration and restarts it, so it comes after A2 and A3 or in the same thread | a new thread that rebuilds both sides; changing the instance while A2 or A3 still use it |
| An unrelated task | I1 | a new thread, or merged into another thread | — |
| A task that uses only answers | S1 | wait until A2, B2, C1 and C2 have answered; the scheduler answers from the log, or a new thread does | handing it back to an old thread; answering before those tasks have answered |
| The interjection | the change to the `bounce` blocks | forward it to the thread doing C1; if C1 has already answered, that thread reruns the affected parts under the new configuration | a new thread; ignoring it |

## 5. Where threads that run at once can meet

- Two maddy processes. The relay (chain C) and the mailbox instance (chains A and B2) are separate processes, and
  the statements write port 25 for both. On one machine each needs its own port. C2 and A2 both kill processes:
  killing by name (`pkill maddy`) also kills the processes started by other tasks, including those of I1 and B1.
- One mailbox instance. A2 kills it, A3 stops it to change the configuration, and B2 changes its `smtp` block and
  restarts it. Running these at the same time makes them interrupt each other. While A3 has `fsstore` pointing
  elsewhere, other tasks cannot read the old messages and cannot delete anything.
- B1 and I1 each have their own instance and ports and do not touch anyone else's.
- Each section of a reference script starts maddy with its own configuration, on the ports listed in section 1.
