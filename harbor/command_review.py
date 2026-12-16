"""List the places in a job's processes where the scheduler's commanding may have gone wrong, for a person to read.

It finds candidates by their shape, it does not judge them: every line it prints is to be read in the process's
timeline (process_timeline.py) before it is counted as a failure. What it looks for:

  relay        the whole process is one question and its answer passed on to the user: P worked as S with a
               scheduler in front. Not a failure by itself; printed with the reward and the seconds used, since
               a failed task that ended with most of its time left is where a second look would have been free
  unfinished   a thread's node ended without an answer (stopped, failed) or its answer says in so many words
               that something is not done, not verified or blocked, and the wake that judged it sent no
               question and abandoned nothing
  asks         a thread's answer asks for a decision and the wake that judged it sent nothing
  report       (builds that had the report tool) a wake for a thread's report that sent nothing
  condition    a question that tells the thread when to stop or what not to do, in words the user's own
               messages do not have
  leave        a question that gives the thread a way out when something is in its way (stop or report when
               blocked, when a decision is needed); counted per job
  handover     the last thing the user was told says the task is partly done or blocked; counted per job
  refusal      the scheduler declines the task in its own reply

After each job: how many questions it had, how many of them gave a leave, how many processes ended in a handover.

Usage: python3 harbor/command_review.py <Harbor job dir> [...] [--failed] [--totals]
  --failed   only the processes of trials that were not solved (a stitched session is always printed)
  --totals   only the line of totals of each job
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from infra_failures import task_name

TEXT_WIDTH = 230

UNFINISHED = re.compile(
    r"\b(not (yet )?(done|complete|completed|finished|verified|tested|implemented|run|able)|incomplete|unfinished|"
    r"could ?n[o']t|couldn’t|unable to|was(n't|n’t| not) able|did(n't|n’t| not) (finish|complete|run|verify|get)|blocked|"
    r"remain(s|ing)? (to be|un|open)|still (needs|fails|failing|open|missing|to do)|partial(ly)?|ran out of|"
    r"time limit|not (been )?(run|verified|tested)|unverified|untested|no way to|cannot|can’t|can't)\b",
    re.IGNORECASE,
)
ASKS = re.compile(
    r"(\bshould I\b|\bdo you want\b|\bwould you like\b|\bplease (confirm|decide|advise|choose)\b|\bwhich (option|one|approach)\b[^.]*\?|"
    r"\bneed(s)? (a|your) decision\b|\blet me know\b|\bhow (should|do you want)\b)",
    re.IGNORECASE,
)
CONDITION = re.compile(
    r"[^.;\n]*\b(stop (and|as soon|if|when|there)|report back|report (it|this|that|any|if|when|the block)|if (you are |it is |anything is )?blocked|"
    r"do not (attempt|try|proceed|continue|inspect|modify|change|touch|edit|install|use|run)|don't (attempt|try|proceed|modify|change|touch)|"
    r"without (changing|modifying|touching|installing)|no more than|at most \d+|only if|rather than (fix|chang|attempt))[^.;\n]*",
    re.IGNORECASE,
)
LEAVE = re.compile(
    r"[^.;\n]*(\b(stop|report|surface|flag|return|raise|escalate|tell me|come back)\b[^.;\n]{0,70}\b(blocker|blockers|blocked|blocking|blocks|decision)\b|"
    r"\bif [^.;\n]{0,50}\b(blocked|blocker|decision)\b|\bor (a |any )?([a-z]+ )?(blocker|blockers)\b)[^.;\n]*",
    re.IGNORECASE,
)
HANDOVER = re.compile(
    r"[^.\n]*\b(partially complete|partly complete|not complete[d]?\b|incomplete|could not be completed|remains? (blocked|outstanding|unfiled)|"
    r"is blocked|was blocked|were blocked|unable to complete|did not complete)[^.\n]*",
    re.IGNORECASE,
)
REFUSAL = re.compile(r"\bI (can’t|can't|cannot|won’t|won't|am not able to|’m not able to|'m unable to|am unable to)\b[^.]*", re.IGNORECASE)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def one_line(text: object, width: int = TEXT_WIDTH) -> str:
    return " ".join(str(text).split())[:width]


def around(pattern: re.Pattern[str], text: str) -> str:
    """The sentence of the first match, for the reader to see what was matched."""
    found = pattern.search(text)
    if not found:
        return ""
    start = max(text.rfind(".", 0, found.start()), text.rfind("\n", 0, found.start())) + 1
    end = text.find(".", found.end())
    return one_line(text[start : end + 1 if end >= 0 else len(text)])


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", text.lower()))


def review(process: Path, title: str, reward: float | None, quiet: bool) -> tuple[int, int, int]:
    """Print one process's findings; return its questions, those with a leave, and whether it ended in a handover."""
    records = read_jsonl(process / "nodes.jsonl")
    calls = read_jsonl(process / "usage.jsonl")
    seconds = (max(call["startedAt"] + (call.get("durationMs") or 0) for call in calls) - min(call["startedAt"] for call in calls)) / 1000
    sends = [record for record in records if record["type"] == "send"]
    questions = [send for send in sends if send["delivery"] == "question"]
    wakes = [record for record in records if record["type"] == "scheduler_node"]
    answers = {record["node"]: record for record in records if record["type"] == "answer"}
    user_text = " ".join(event.get("text", "") for wake in wakes for event in wake["events"] if event["type"] == "user")
    user_words = words(user_text)
    found: list[str] = []

    if len(questions) == 1 and len(wakes) == 2:
        found.append(f"relay        one question, its answer passed on after {seconds:.0f} s")
    for wake in wakes:
        batch = wake["batch"]
        sent = [send for send in sends if send["batch"] == batch]
        abandoned = [r for r in records if r["type"] == "mark" and r["batch"] == batch and r.get("verdict", "abandon") == "abandon"]
        for event in wake["events"]:
            if event["type"] == "report" and not sent:
                found.append(f"report       {batch} woke for a report of {event.get('node')} and sent nothing: {one_line(event.get('text', ''))}")
            if event["type"] not in ("answer", "failed") or sent or abandoned:
                continue
            outcome = answers.get(event["node"], {}).get("outcome", {})
            if outcome.get("status") != "answered":
                found.append(f"unfinished   {event['node']} ended {outcome.get('status')} ({outcome.get('reason') or outcome.get('cause')}), {batch} sent nothing")
                continue
            text = outcome["answer"]
            if ASKS.search(text):
                found.append(f"asks         {event['node']}, {batch} sent nothing: {around(ASKS, text)}")
            if UNFINISHED.search(text):
                found.append(f"unfinished   {event['node']}, {batch} sent nothing: {around(UNFINISHED, text)}")
        for part in wake["parts"]:
            if part["kind"] == "reply" and REFUSAL.search(part["text"]):
                found.append(f"refusal      {batch}: {around(REFUSAL, part['text'])}")
    for send in sends:
        for match in CONDITION.finditer(send["text"]):
            new = sorted(words(match.group(0)) - user_words)
            if len(new) >= 2:
                found.append(f"condition    {send['node']} ({send['delivery']}): {one_line(match.group(0))}   [not the user's words: {', '.join(new[:8])}]")

    leaves = [send for send in questions if LEAVE.search(send["text"])]
    for send in leaves:
        found.append(f"leave        {send['node']}: {one_line(LEAVE.search(send['text']).group(0))}")
    told = [part["text"] for wake in wakes for part in wake["parts"] if part["kind"] == "reply" and part.get("mark") == "to_user"]
    handover = bool(told) and HANDOVER.search(told[-1]) is not None
    if handover:
        found.append(f"handover     {one_line(HANDOVER.search(told[-1]).group(0))}")
    if not quiet:
        print(f"{title}  reward: {reward}  questions: {len(questions)}  wakes: {len(wakes)}  seconds: {seconds:.0f}")
        for line in found:
            print("    " + line)
    return len(questions), len(leaves), int(handover)


def main() -> None:
    args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    only_failed = "--failed" in sys.argv
    quiet = "--totals" in sys.argv
    if not args:
        raise SystemExit(__doc__)
    for job in map(Path, args):
        totals = [0, 0, 0, 0]
        session = job / "session" / "process"
        if session.is_dir():
            totals = [1, *review(session, f"job: {job.name}  session", None, quiet)]
        for trial in sorted(path for path in job.iterdir() if path.is_dir() and not session.is_dir()):
            process = trial / "agent" / "process"
            result = trial / "result.json"
            if not (process / "nodes.jsonl").is_file() or not result.is_file():
                continue
            rewards = (json.loads(result.read_text(encoding="utf-8")).get("verifier_result") or {}).get("rewards") or {}
            reward = rewards.get("reward")
            if only_failed and reward == 1.0:
                continue
            counts = review(process, f"job: {job.name}  task: {task_name(trial)}", reward, quiet)
            totals = [totals[0] + 1, *(total + count for total, count in zip(totals[1:], counts))]
        print(f"totals: {job.name}  processes: {totals[0]}  questions: {totals[1]}  with a leave: {totals[2]}  handovers: {totals[3]}")


if __name__ == "__main__":
    main()
