"""A session with dependencies (experiment_plan.md 7.1): turns a session file into what a run and its grading need.

A session file (harbor/scenarios/dependent_sessions/<repository>/session*.json) names the QnA task whose
container the whole session shares, and the session's messages in the order they are written for. A message
holds questions (each with an id, its text and its rubrics) or a change of a question's requirement, and says
when it arrives: `afterSeconds` from the start, `during` the work on a question, or `afterAnswer` of a question
plus `seconds`.

    dependent_session.py messages <session file> <form> <out.json>
        The messages as `pi polyact --messages-file` takes them (polyact_session.py, messages_file). Form S: the
        single agent takes a question up when the ones before it are answered, so a message that arrives during
        a question or after an answer is sent GAP seconds after the message before it and waits its turn; a change of requirement
        is said to the agent's thread at its time, as a steer into the node at work.

    dependent_session.py tests <session file> <official tests folder> <out folder>
        For every question a folder <out>/<id>/tests: the QnA grader of the official task with this question's
        rubrics and, as the problem statement, its text (and the texts named in `judged_with`).

    dependent_session.py summary <session file> <graded folder>
        One line per question from <graded>/<id>/verifier/reward.json and the rubrics that did not pass.

    dependent_session.py graph <session file>
        The session's dependency graph: for every question, the earlier questions it needs and where what it needs
        is kept (in the answer, in the container, or only in the context of whoever did the earlier work).

    dependent_session.py alone <session file> <answers folder> <out folder> <mode>
        For every question that needs earlier ones, a session of that question alone: <out>/<id>/session.json.
        Before the question stands the record of the questions it needs. Mode `questions`: their texts only, for a
        new container. Mode `log`: their texts and the answers from <answers folder>, for a new container. Mode
        `snapshot`: the same as `log`, for a copy of the container as the earlier work left it. Comparing the
        three with the question's cost and result inside the session shows what the later question takes from
        the earlier work, and from where.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

# Seconds between two messages that are sent one after the other (experiment_plan.md 4.4).
GAP = 30

ANSWERS = "/logs/agent/answers"

OPENING = """This session is a series of questions about one code repository. All of them are worked on in the same \
container, which has the repository at `{repository}`: the tools read, bash, edit and write act there when called \
with `task` set to "t1". What the work on one question leaves in the container (files, running programs) is \
still there for the questions after it.

Every question has an id and an answer file of its own: the complete final answer to question <id> goes to \
`{answers}/<id>.txt`, wrapped in <<FINAL_ANSWER>> tags. Do not only print an answer in chat output; the answer \
files are required for scoring. Use this exact format:

```bash
mkdir -p {answers}
cat <<'ANSWER_EOF' > {answers}/<id>.txt
<<FINAL_ANSWER>>
Your comprehensive answer here, including all relevant findings, code references, and explanations.
<<FINAL_ANSWER>>
ANSWER_EOF
```

Work only from the repository and environment provided; do not look up these questions or their answers online."""

QUESTION = """# Question {id}

{text}

The answer to question {id} goes to `{answers}/{id}.txt`, wrapped in <<FINAL_ANSWER>> tags."""

# The official grader's own files; rubrics.json and prompt.txt are the question's.
GRADER_FILES = (
    "evaluate_answer.py",
    "judge_client.py",
    "system_prompt.txt",
    "test.sh",
    "user_prompt_template.txt",
    "verifier_report.py",
)


def load(path: str) -> tuple[dict, Path]:
    file = Path(path).resolve()
    return json.loads(file.read_text(encoding="utf8")), file.parent


def questions(session: dict) -> list[dict]:
    return [question for message in session["messages"] for question in message.get("questions", [])]


def text_of(message: dict, folder: Path, repository: str, first: bool) -> str:
    if "change" in message:
        return (folder / message["change"]).read_text(encoding="utf8").strip()
    parts = [OPENING.format(repository=repository, answers=ANSWERS)] if first else []
    parts += [
        QUESTION.format(id=q["id"], text=(folder / q["text"]).read_text(encoding="utf8").strip(), answers=ANSWERS)
        for q in message["questions"]
    ]
    return "\n\n".join(parts) + "\n"


def messages(session: dict, folder: Path, form: str) -> list[dict]:
    out: list[dict] = []
    for index, message in enumerate(session["messages"]):
        arrives = message["arrives"]
        after = arrives["afterSeconds"] if "afterSeconds" in arrives else out[-1]["afterSeconds"] + GAP
        if out and after <= out[-1]["afterSeconds"]:
            raise SystemExit(f"message {index + 1} would not arrive after the one before it")
        entry = {"afterSeconds": after, "text": text_of(message, folder, session["repository"], index == 0)}
        if "change" in message and form == "S":
            # The single agent takes the change as a steer into the node at work; a scheduler gets it as a message.
            entry["thread"] = "main"
        out.append(entry)
    return out


def write_tests(session: dict, folder: Path, official: Path, out: Path) -> None:
    for question in questions(session):
        tests = out / question["id"] / "tests"
        tests.mkdir(parents=True, exist_ok=True)
        for name in GRADER_FILES:
            shutil.copyfile(official / name, tests / name)
        rubrics = json.loads((folder / question["rubrics"]).read_text(encoding="utf8"))
        # The grader's rubric objects have these three keys; ours also name their evidence.
        kept = [{key: rubric[key] for key in ("id", "title", "annotations")} for rubric in rubrics]
        (tests / "rubrics.json").write_text(json.dumps(kept, indent=2) + "\n", encoding="utf8")
        texts = [question["text"], *question.get("judged_with", [])]
        statement = "\n\n".join((folder / name).read_text(encoding="utf8").strip() for name in texts)
        (tests / "prompt.txt").write_text(statement, encoding="utf8")


def summary(session: dict, graded: Path) -> None:
    right = 0
    for question in questions(session):
        folder = graded / question["id"] / "verifier"
        try:
            reward = json.loads((folder / "reward.json").read_text(encoding="utf8"))
        except OSError:
            print(f"{question['id']}: not graded")
            continue
        right += int(reward.get("reward", 0) == 1)
        flags = {key: reward[key] for key in ("not_graded", "judge_unusable", "num_unrated_must_have") if reward.get(key)}
        print(f"{question['id']}: reward {reward.get('reward')} rubrics {reward.get('rubrics_agg_score')} {flags or ''}")
        try:
            results = json.loads((folder / "evaluation_results.json").read_text(encoding="utf8"))
        except OSError:
            continue
        # verifier_report.py: the report's "rubrics" block lists every rubric in "rubric_scores"; a negative
        # rubric's reward is already flipped, so 1 always means passed.
        for entry in (results.get("rubrics") or {}).get("rubric_scores", []):
            if entry["reward"] != 1:
                print(f"    not passed: {entry['title']}" + (f" [{entry['error']}]" if entry["error"] else ""))
    print(f"right: {right} of {len(questions(session))}")


def needed(session: dict, target: str) -> list[str]:
    """The questions the target needs, directly or through others, in the session's order."""
    found: set[str] = set()
    front = [target]
    while front:
        current = front.pop()
        for edge in session.get("edges", []):
            if edge["to"] == current and edge["from"] not in found:
                found.add(edge["from"])
                front.append(edge["from"])
    return [question["id"] for question in questions(session) if question["id"] in found]


def graph(session: dict) -> None:
    names = {question["id"]: question.get("task", question["id"]) for question in questions(session)}
    for question in questions(session):
        edges = [edge for edge in session.get("edges", []) if edge["to"] == question["id"]]
        print(f"{question['id']} ({names[question['id']]}): " + ("needs nothing earlier" if not edges else ""))
        for edge in edges:
            print(f"    {edge['from']} ({names[edge['from']]}) [{edge['kind']}] {edge['what']}")


RECORD = {
    "questions": "Before this question you were asked the questions below, in this order. Your work on them and "
    "your answers are not available, and this container is new: nothing you built or ran then exists here.",
    "log": "Before this question you were asked the questions below, in this order, and you answered them; your "
    "answers are given with them. That was in another container. This container is new: nothing you built or ran "
    "then exists here.",
    "snapshot": "Before this question you were asked the questions below, in this order, and you answered them; "
    "your answers are given with them. The container is the one you worked in: the files you left are still "
    "there, the programs you started are not running any more.",
}


def alone(session: dict, folder: Path, answers: Path, out: Path, mode: str) -> None:
    by_id = {question["id"]: question for question in questions(session)}
    changes = {message["of"]: message["change"] for message in session["messages"] if "change" in message}
    for target in questions(session):
        earlier = needed(session, target["id"])
        if not earlier:
            continue
        if mode != "questions" and not all((answers / f"{name}.txt").exists() for name in earlier):
            print(f"{target['id']}: left out, not every earlier answer is there yet")
            continue
        parts = [RECORD[mode]]
        for name in earlier:
            parts.append(f"#### Earlier question {name}\n\n" + (folder / by_id[name]["text"]).read_text(encoding="utf8").strip())
            if name in changes:
                parts.append("#### A correction to it, sent while you worked on it\n\n" + (folder / changes[name]).read_text(encoding="utf8").strip())
            if mode != "questions":
                answer = (answers / f"{name}.txt").read_text(encoding="utf8").replace("<<FINAL_ANSWER>>", "").strip()
                parts.append(f"#### Your answer to {name}\n\n{answer}")
        parts.append("#### The question to answer now\n\n" + (folder / target["text"]).read_text(encoding="utf8").strip())
        home = out / target["id"]
        home.mkdir(parents=True, exist_ok=True)
        (home / "task.md").write_text("\n\n".join(parts) + "\n", encoding="utf8")
        shutil.copyfile(folder / target["rubrics"], home / "rubrics.json")
        # The grader is given the question as it stands in the session, not the record before it.
        shutil.copyfile(folder / target["text"], home / "question.md")
        single = {"name": f"{session['name']}-{target['id']}-{mode}", "task": session["task"], "repository": session["repository"],
                  "messages": [{"questions": [{"id": target["id"], "text": "task.md", "rubrics": "rubrics.json"}],
                                "arrives": {"afterSeconds": 0}}]}
        (home / "session.json").write_text(json.dumps(single, indent=2) + "\n", encoding="utf8")
        print(f"{target['id']}: needs {' '.join(earlier)}; {len((home / 'task.md').read_text(encoding='utf8'))} characters")


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    command = sys.argv[1]
    session, folder = load(sys.argv[2])
    if command == "messages":
        Path(sys.argv[4]).write_text(json.dumps(messages(session, folder, sys.argv[3]), indent=2) + "\n", encoding="utf8")
    elif command == "tests":
        write_tests(session, folder, Path(sys.argv[3]), Path(sys.argv[4]))
    elif command == "summary":
        summary(session, Path(sys.argv[3]))
    elif command == "task":
        print(session["task"])
    elif command == "count":
        print(len(questions(session)))
    elif command == "graph":
        graph(session)
    elif command == "alone":
        alone(session, folder, Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
