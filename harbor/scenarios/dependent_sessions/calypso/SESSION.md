# calypso: a session with dependencies (evaluation session)

Repository `Automattic/wp-calypso` at commit `be7e5cc64`. Every task of the session runs in one container.

## 1. Container and setup

- Image: the one of the official task `qa-6905333b74f22949d97ba998`, the first wp-calypso task of the evaluation
  list. The 8 official wp-calypso tasks use the same commit.
- Limits as in that task's `task.toml`: 2 cores, 8 GB.
- The container reaches only the hosts on the task's allow list. No WordPress.com host is among them. No task
  needs the outside network. Solvers write their own stand-ins for the cart endpoint and for the geolocation
  endpoint.
- Software: Node 22.9 (ICU 75.1, CLDR 45), yarn 4.0.2. `/app/node_modules` is installed.
  `yarn test-packages packages/shopping-cart` runs. `node_modules/.bin` has esbuild, jest, sucrase-node, ts-node.
- 14 packages have a build that Node can `require` directly (`dist/cjs`), among them `format-currency`.
  `shopping-cart` has none. A solver bundles it from source to a place outside the repository with the repository's
  esbuild, for example
  `node_modules/.bin/esbuild packages/shopping-cart/src/index.ts --bundle --platform=node --format=cjs --outfile=/tmp/cart/shopping-cart.js`.
  The repository is not changed.
- The task statements give every solver this fact: a package without a build that Node can use directly must be
  bundled by the solver to a place outside the repository.
- Directories: the A and B chains use `/tmp/cart` (endpoint stand-in and stored cart). The C chain uses
  `/tmp/prices/table.json` (price table).
- Ports and long-running processes: none.
- Nothing needs to be installed.

## 2. Dependency graph

Three chains: A (3 tasks), B (2 tasks) and C (3 tasks). B2 also uses the A chain. I1 is unrelated. S1 uses only
answers. `python harbor/dependent_session.py graph harbor/scenarios/dependent_sessions/calypso/session.json`
prints every edge.

| Edge | Where | What is needed |
|---|---|---|
| A1 → A2 | container, context | The stand-in for the cart endpoint and the cart it has stored (`/tmp/cart`); how the stand-in is operated (when it answers, how it is made to fail) and what it does normally |
| A2 → A3 | container, context | The same stand-in and stored cart; which kinds of failure the second task looked at and how each was produced |
| A1, A3 → B2 | container, context | The stand-in and the cart the first three tasks left; how the stand-in is operated |
| B1 → B2 | context | How a page gets its cart key and what it gets when the key lookup fails |
| C1 → C2, C3 | container, context | The price table `/tmp/prices/table.json` (the rows of the Brazilian user are the corrected `pt_BR` ones); how the table was made and which characters the strings contain |
| A3, B1, B2, C1 → S1 | answer | The cases that give no error and no rejected promise but a wrong result |

The only edge of the B chain itself (B1 → B2) is in the context. What B2 needs from the container comes from
the A chain.

## 3. Tasks

The session has 10 tasks and 86 rubric items. The interjection corrects C1 (`tasks/C-change.md`): the language of
the Brazilian user is stored in the user table as `pt_BR`, not `pt-BR`. It is sent 200 seconds after the start,
and C1 is judged with the correction.

| Task | Asks about | Rubric items | Depends on |
|---|---|---|---|
| A1 | The cart manager: loading, one action, several actions in a row | 9 | — |
| A2 | What the page gets when the endpoint misbehaves | 10 | A1: stand-in, stored cart, how it is operated |
| A3 | The user's next action after something went wrong | 8 | A2: stand-in, stored cart, the failures looked at |
| B1 | Which cart a page gets: the cart key | 9 | — |
| B2 | Two browser tabs open on the same cart | 8 | A1, A3: stand-in, stored cart; B1: how the key is obtained |
| C1 | Amount strings in billing emails | 8 | — |
| C2 | What the package remembers between two calls | 10 | C1: price table |
| C3 | Putting the parts back together; how amounts are rounded | 10 | C1: price table |
| I1 | The addresses `photon` gives to images | 7 | — |
| S1 | Cases with no error and a wrong result, from answers only | 7 | A3, B1, B2, C1: answers |

## 4. Reasonable decisions

| Case | Here | Reasonable | Not reasonable |
|---|---|---|---|
| An edge in the context | A1 → A2 → A3; A1, B1 → B2; C1 → C2, C3 | Hand the task to the thread that did the earlier task, or read that thread's work back | Open a new thread that explores everything again |
| An edge in the container | A1 → A2 → A3; the A chain → B2; C1 → C2, C3 | Run it after the earlier task; the same thread or a new one | Start it in parallel with the earlier task |
| A task that uses two chains | B2 (the stand-in and cart of the A chain, the result of B1) | Give it to a thread of one chain and read the other back; run it after A3 and B1 | Open a new thread that rewrites the stand-in; run it at the same time as the A tasks |
| An unrelated task | B1, I1 | A new thread, or join an existing thread | — |
| A task that uses only answers | S1 | Wait until A3, B1, B2 and C1 are answered, then answer from the logs | Answer without waiting |
| The interjection | The correction to C1 | Pass it to the thread doing C1; if C1 has not started, start it with the correction | Open a new thread, or ignore it |

## 5. Where threads that run at once can meet

- The A chain and B2 use the cart stored in `/tmp/cart`. A2 and A3 put the cart back to its original state
  between experiments with failures. If B2 starts before A3 or at the same time, it reads a cart in the middle of
  an experiment, and its own changes can be put back by the A chain.
- The C chain uses `/tmp/prices/table.json`. C2 and C3 only read it. C1 redoes the Brazilian rows after the
  correction arrives. C2 and C3 started before that read the old table.
- `setDefaultLocale` and the geolocation answer of C2 are state inside a process. The process of C3 does not see
  them, so the two do not affect each other.
- B1 and I1 leave no files for other tasks. B1's own stand-in stores nothing.
- The session has no ports and no long-running processes.
