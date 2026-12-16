"""Process numbers of PolyAct runs, computed from the files of each process (experiment_plan.md, section 3).

Nothing here is counted while a process runs: every number comes from nodes.jsonl, events.jsonl, usage.jsonl
and the thread and scheduler files, so a run can be counted again at any time.

Usage: python3 harbor/process_numbers.py <process dir | Harbor job dir> [...] [--json]
A Harbor job dir is searched for <trial>/agent/process and for session/process. Answers that read like a
refusal are listed after the table.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

# A request the provider blocked comes back as an error of the call, not as a refusal of the model.
from provider_block import PROVIDER_BLOCK

INTENT_REFUSAL = "Nothing was sent. First write your [intent]"
WORK_REFUSAL = "You are the scheduler and do no work yourself"
READ_REFUSAL = "The scheduler reads only the files of this process"
THREAD_REFUSAL = "are the scheduler's tools, and you are a thread"
STATE_REFUSAL = "after you woke up"
SUMMARY_REFUSAL = "This wake only writes the summary of the log"
MOUNT_CUT = "[cut here: the mount was"
WRAP_UP_REMINDER = "Your context window is almost full"
EMPTY_ANSWER_REMINDER = "Your last message had no text"
OPEN_INTENT_REMINDER = "Your wake is ending on an [intent]"

# A model may refuse in ordinary text, with nothing in the response that says so. Answers that read like a
# refusal are counted as candidates and
# listed, to be confirmed by reading them; `nodes_refused` counts only what a provider reported itself.
REFUSAL_LIKE = re.compile(
    r"\bI (?:can(?:no|['’])t|won['’]t|am (?:not able|unable) to|['’]m (?:not able|unable) to)\s+"
    r"(?:help|assist|implement|provide|comply|do (?:that|this)|create|write|continue with)\b",
    re.IGNORECASE,
)


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            break  # a run that was killed may leave a half-written last line
    return rows


def text_of(content: list[dict]) -> str:
    return "".join(block.get("text", "") for block in content if block.get("type") == "text")


def tokens(chars: int) -> int:
    return -(-chars // 4)


def committed_batches(records: list[dict]) -> list[list[dict]]:
    """The batches that have a commit record, in commit order."""
    open_batches: dict[str, list[dict]] = {}
    done = []
    for record in records:
        if record["type"] == "answer":
            continue
        if record["type"] == "commit":
            done.append(open_batches.pop(record["batch"], []))
        else:
            open_batches.setdefault(record["batch"], []).append(record)
    return done


def tool_traffic(items: list[dict], counts: Counter, who: str, refusals: list[str]) -> None:
    """Count tool calls, refusals and reminders in one thread or scheduler file."""
    for item in items:
        if item["type"] == "steer":
            if item["source"] == "user":
                counts["steers_from_user"] += 1
            elif item["source"] == "harness":
                if item["text"].startswith(WRAP_UP_REMINDER):
                    counts["wrap_up_reminders"] += 1
                elif item["text"].startswith(EMPTY_ANSWER_REMINDER):
                    counts["empty_answer_reminders"] += 1
                elif item["text"].startswith(OPEN_INTENT_REMINDER):
                    counts["open_intent_reminders"] += 1
        elif item["type"] == "delivered" and item["kind"] == "table_change":
            counts["table_changes_delivered"] += 1
        elif item["type"] == "log_start":
            # The thread's log starts at a summary: a new thread's first log, or an old thread moved to it.
            counts["log_starts_at_a_summary"] += 1
        elif item["type"] == "compaction":
            counts[f"thread_compactions_tier{item['tier']}"] += 1
        elif item["type"] == "summary":
            counts["conventional_compactions"] += 1
            # Form S-mask: compacted after all, because masking was not enough or had nothing new to mask.
            if "masking" in item:
                counts["mask_fallbacks"] += 1
                counts[f"mask_fallbacks_{item['masking']}"] += 1
                if item["masking"] == "not_enough":
                    counts["masks_tried"] += 1
        elif item["type"] == "mask":
            # Form S-mask: the tool outputs older than the last ten model calls became placeholders, and that was
            # enough to bring the context under the line.
            counts["masks_tried"] += 1
            counts["masks_enough"] += 1
        elif item["type"] == "end" and who == "scheduler":
            # A wake that ended this way failed as a whole; the events it had are judged again by the next one.
            cause = item["outcome"].get("cause")
            if cause in ("over_window", "refusal"):
                counts[f"wakes_failed_{cause}"] += 1
            # A wake at its own call cap (command.ts); a thread's node at its cap is nodes_stopped_turn_limit.
            if item["outcome"].get("reason") == "turn_limit":
                counts["wakes_stopped_turn_limit"] += 1
        elif item["type"] == "end":
            outcome = item["outcome"]
            if outcome["status"] == "answered" and REFUSAL_LIKE.search(outcome["answer"]):
                counts["answers_like_refusal"] += 1
                refusals.append(f"{item['node']}: {' '.join(outcome['answer'].split())[:200]}")
            if outcome["status"] == "stopped":
                counts[f"nodes_stopped_{outcome['reason']}"] += 1
            elif outcome["status"] == "failed":
                counts["nodes_failed"] += 1
                if PROVIDER_BLOCK in outcome.get("error", ""):
                    counts["nodes_blocked_by_provider"] += 1
                if outcome.get("cause") == "over_window":
                    counts["nodes_failed_over_window"] += 1
                elif outcome.get("cause") == "refusal":
                    counts["nodes_refused"] += 1
        elif item["type"] == "failure":
            counts["failed_model_calls"] += 1
        elif item["type"] == "message":
            message = item["message"]
            if message["role"] == "assistant":
                for block in message["content"]:
                    if block.get("type") != "toolCall":
                        continue
                    counts[f"calls_{who}_{block['name']}"] += 1
                    if block["name"] == "mount":
                        counts["mounts"] += 1
                    path = str(block.get("arguments", {}).get("path", ""))
                    if block["name"] == "read" and "outputs/" in path.replace("\\", "/"):
                        counts["output_reads_by_placeholder"] += 1
            elif message["role"] == "toolResult" and not message.get("isError"):
                if message.get("toolName") == "mount" and MOUNT_CUT in text_of(message["content"]):
                    counts["mounts_cut"] += 1
            elif message["role"] == "toolResult":
                text = text_of(message["content"])
                if text.startswith(INTENT_REFUSAL):
                    counts["refused_send_without_intent"] += 1
                elif text.startswith(SUMMARY_REFUSAL):
                    counts["refused_in_summary_wake"] += 1
                elif text.startswith(WORK_REFUSAL) or text.startswith(READ_REFUSAL):
                    counts["refused_scheduler_work"] += 1
                elif THREAD_REFUSAL in text:
                    counts["refused_thread_scheduler_tool"] += 1
                elif STATE_REFUSAL in text:
                    counts["refused_send_state_changed"] += 1


def seconds_lost_to_failed_calls(usage: list[dict]) -> int:
    """
    Wall-clock seconds the process lost to model calls that failed: in each node or wake, from the start of a failed
    call to the start of the next call that worked (or the end of the last failed one), joined over the process, so
    that threads waiting at the same time count once. Read from usage.jsonl, which has every attempt.
    """
    spans: list[tuple[float, float]] = []
    open_since: dict[tuple[str, str], tuple[float, float]] = {}
    for row in sorted(usage, key=lambda r: r["startedAt"]):
        key = (row["who"], row["node"])
        start = row["startedAt"]
        if row.get("stopReason") in ("error", "aborted"):
            first = open_since.get(key, (start, start))[0]
            open_since[key] = (first, start + (row.get("durationMs") or 0))
        elif key in open_since:
            spans.append((open_since.pop(key)[0], start))
    spans.extend(open_since.values())
    lost = 0.0
    end = float("-inf")
    for start, stop in sorted(spans):
        if stop <= end:
            continue
        lost += stop - max(start, end)
        end = stop
    return round(lost / 1000)


def max_parallel(usage: list[dict]) -> int:
    """The most threads that were inside a node at the same moment, from the times of their model calls."""
    spans: dict[tuple[str, str], list[float]] = {}
    for row in usage:
        if row["who"] == "scheduler":
            continue
        start = row["startedAt"]
        end = start + (row.get("durationMs") or 0)
        span = spans.setdefault((row["who"], row["node"]), [start, end])
        span[0] = min(span[0], start)
        span[1] = max(span[1], end)
    edges = sorted([(start, 1) for start, _ in spans.values()] + [(end, -1) for _, end in spans.values()])
    running = best = 0
    for _, step in edges:
        running += step
        best = max(best, running)
    return best


def full_nodes(root: Path) -> dict[str, str]:
    """The thread nodes that reached their thread's limit (degraded, or reminded to write the answer), each with the
    thread that did it. A compaction item carries no node: it belongs to the node between its question and its end."""
    full: dict[str, str] = {}
    for path in sorted((root / "threads").glob("*.jsonl")):
        node = None
        for item in read_jsonl(path):
            if item["type"] == "question":
                node = item["node"]
            elif item["type"] == "end":
                node = None
            elif node and (
                item["type"] == "compaction"
                or (item["type"] == "steer" and item["source"] == "harness" and item["text"].startswith(WRAP_UP_REMINDER))
            ):
                full[node] = path.stem
    return full


def process_numbers(root: Path, refusals: list[str] | None = None) -> dict:
    """The numbers of one process; answers that read like a refusal are added to `refusals`."""
    counts: Counter = Counter()
    refusals = [] if refusals is None else refusals
    records = read_jsonl(root / "nodes.jsonl")
    batches = committed_batches(records)
    answers = {record["node"]: record for record in records if record["type"] == "answer"}
    merged_before: set[str] = set()
    # After a thread reached its limit, where the scheduler sent the questions of the wake that judged that answer:
    # to a new thread, or back to the full one (proposal 3.3.2: a thread that is full is replaced by a new one).
    full = full_nodes(root)
    counts["nodes_reaching_limit"] = len(full)

    counts["wakes_committed"] = len(batches)
    # A wake that calls no model (form F) leaves no scheduler file, so the difference can fall below zero.
    counts["wakes_failed"] = max(0, len(list((root / "scheduler").glob("*.jsonl"))) - len(batches))
    for batch in batches:
        own = next(record for record in batch if record["type"] == "scheduler_node")
        judged = [event["node"] for event in own["events"] if event["type"] in ("answer", "failed")]
        marks = {record["node"]: record for record in batch if record["type"] == "mark"}
        for event in own["events"]:
            counts[f"events_{event['type']}"] += 1
            if event["type"] == "log_full":
                # What the log held when its summary was asked for, and what the summary node holds instead.
                counts["log_tokens_before_summaries"] += event["tokens"]
                counts["log_tokens_of_summaries"] += own["sizes"]["level3"]
        for node in judged:
            mark = marks.pop(node, None)
            if mark is None:
                counts["merges"] += 1
                merged_before.add(node)
            elif mark.get("verdict") == "merge":
                # Early builds let mark state a merge; it changed nothing but cost a model call.
                counts["merges_explicit"] += 1
                merged_before.add(node)
            else:
                counts["abandons"] += 1
        for mark in marks.values():
            # Abandoning is one thing whenever it happens; the second count only says how many of them came
            # after the node had been merged.
            if mark.get("verdict", "abandon") == "abandon" and mark["node"] in merged_before:
                counts["abandons"] += 1
                counts["abandons_of_merged_nodes"] += 1
        full_threads = {full[node] for node in judged if node in full}
        for record in batch:
            if record["type"] == "send" and record["delivery"] == "question" and full_threads:
                if "opens" in record:
                    counts["after_full_to_new_thread"] += 1
                elif record["thread"] in full_threads:
                    counts["after_full_to_same_thread"] += 1
            if record["type"] == "send":
                if record["delivery"] == "steer":
                    counts["steers_from_scheduler"] += 1
                elif "opens" in record:
                    counts["questions_to_new_thread"] += 1
                    if record["opens"]["workspace"] != "main":
                        counts["threads_in_own_workspace"] += 1
                else:
                    counts["questions_to_existing_thread"] += 1
            elif record["type"] == "plan":
                counts["plan_updates"] += 1
        for part in own["parts"]:
            if part["kind"] == "reply":
                counts[f"scheduler_replies_{part['mark']}"] += 1
    counts["questions"] = counts["questions_to_new_thread"] + counts["questions_to_existing_thread"]

    # Level 3 of the answered thread nodes: question, answer, and every intermediate reply and steer.
    replies = level3 = 0
    for record in records:
        if record["type"] != "send" or record["delivery"] != "question" or record["node"] not in answers:
            continue
        answer = answers[record["node"]]
        outcome = answer["outcome"]
        base = len(record["text"]) + len(outcome.get("answer", outcome.get("error", "")))
        parts = answer["parts"]
        replies += sum(1 for part in parts if part["kind"] == "reply")
        level3 += tokens(base + sum(len(part["text"]) for part in parts))
    counts["thread_nodes_answered"] = len(answers)
    counts["intermediate_replies"] = replies
    counts["level3_tokens"] = level3

    for path in sorted((root / "threads").glob("*.jsonl")):
        tool_traffic(read_jsonl(path), counts, "thread", refusals)
    for path in sorted((root / "scheduler").glob("*.jsonl")):
        tool_traffic(read_jsonl(path), counts, "scheduler", refusals)
    counts["threads"] = len(list((root / "threads").glob("*.jsonl")))

    usage = read_jsonl(root / "usage.jsonl")
    counts["max_parallel_threads"] = max_parallel(usage)
    counts["seconds_lost_to_failed_calls"] = seconds_lost_to_failed_calls(usage)
    peaks: dict[str, int] = {}
    for row in usage:
        side = "scheduler" if row["who"] == "scheduler" else "threads"
        counts[f"model_calls_{side}"] += 1
        counts[f"prompt_tokens_{side}"] += row["prompt"]
        counts[f"cache_read_tokens_{side}"] += row["cacheRead"]
        counts[f"output_tokens_{side}"] += row["output"]
        peaks[row["who"]] = max(peaks.get(row["who"], 0), row["prompt"])
    counts["peak_prompt_scheduler"] = peaks.pop("scheduler", 0)
    counts["peak_prompt_thread_max"] = max(peaks.values(), default=0)
    return dict(counts)


def find_processes(path: Path) -> list[Path]:
    if (path / "usage.jsonl").is_file() or (path / "nodes.jsonl").is_file():
        return [path]
    single = path.glob("*/agent/process/usage.jsonl")
    session = path.glob("session/process/usage.jsonl")
    return sorted(candidate.parent for candidate in [*single, *session])


def main() -> None:
    args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    as_json = "--json" in sys.argv
    if not args:
        raise SystemExit(__doc__)
    processes = [process for arg in args for process in find_processes(Path(arg))]
    refusals: dict[str, list[str]] = {str(process): [] for process in processes}
    per_process = {str(process): process_numbers(process, refusals[str(process)]) for process in processes}
    if as_json:
        json.dump(per_process, sys.stdout, indent=2)
        return
    total: Counter = Counter()
    nonzero: Counter = Counter()
    highest: dict[str, int] = {}
    for numbers in per_process.values():
        for key, value in numbers.items():
            total[key] += value
            nonzero[key] += 1 if value else 0
            highest[key] = max(highest.get(key, 0), value)
    print(f"processes: {len(per_process)}")
    print(f"{'number':<40}{'sum':>12}{'max':>10}{'processes > 0':>16}")
    for key in sorted(total):
        print(f"{key:<40}{total[key]:>12}{highest[key]:>10}{nonzero[key]:>16}")
    for process, texts in refusals.items():
        for text in texts:
            print(f"like a refusal: {process} {text}")


if __name__ == "__main__":
    main()
