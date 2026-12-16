"""Checks to run on a machine before a batch of jobs is started on it. Each one guards against a failure that
would otherwise show up hours into a batch, as failed trials that have to be run again.

  * the Codex login must outlive the batch. Every job works on a copy of the login file, so a token that is
    renewed in the middle of a job is renewed in a copy that is thrown away; the jobs after it would fail.
    Log in again on one machine and copy the file to the others before the stored token comes close to its end;
  * the disk must have room for the task images and the jobs' files;
  * Docker must be able to create a network per task container: its default address pools give about thirty,
    one stitched session of twenty tasks beside a job of single tasks is more (the daemon needs
    "default-address-pools" in /etc/docker/daemon.json);
  * no containers left behind by a job that was killed;
  * the harness that will run is the one that was built: the bundle is newer than the checkout's last commit;
  * a machine that stops itself a fixed time after its start must not stop in the middle of the batch. The
    time is systemd's scheduled shutdown, which setup_machine.sh's service sets at every start. From half the time on
    the check reminds; with less left than the batch needs it fails. Stopping and starting the machine
    between two batches begins the time anew.
  * Ubuntu's package archive must answer. Task containers resolve names through the machine; when the
    archive does not answer, a container that installs a package hangs (two Terminal-Bench trials ended in
    Harbor's limit on the agent's setup, which installs git where the image has none). setup_machine.sh
    points the archive's names at the cloud's regional mirror;
  * a task's container must have its names resolved from the host's side. With a DNS server configured for
    Docker the question is sent from inside the container, and Harbor's egress sidecar rejects it while a
    task's allowlist is in force: every trial of two single-task SWE-bench Pro jobs failed at its first
    model call that way;
  * QnA's graders reach the judge through the forwarder on the machine (judge_forward.sh): from a container
    on a network like a task's, the address in ~/.polyact/judge-verifier.env must answer. A grader that
    cannot reach it fails every rubric, and the trial has to be run again.
  * the processor is reported, not checked: a tier may run on machines of either family, and only a task's
    forms must share a machine (experiment_plan.md 9.1). A Google E2 machine may come back on a host of the
    other family after a stop; each job's log records the processor it ran on (run_job.sh, run_session.sh).

Usage: python3 harbor/preflight.py [--min-hours 36] [--min-free-gb 30] [--batch-hours 4]
Environment: POLYACT_AUTH_FILE (default ~/.polyact/auth.json). Exit code 1 when a check fails.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUNDLE = REPO / "packages" / "coding-agent" / "dist" / "bundle" / "cli.js"


def run(*command: str, cwd: Path | None = None) -> str:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else ""


def login_hours_left() -> float | None:
    """Hours until the stored access token expires; None when there is no Codex login."""
    path = Path(os.environ.get("POLYACT_AUTH_FILE", Path.home() / ".polyact" / "auth.json"))
    if not path.is_file():
        return None
    expires = (json.loads(path.read_text()).get("openai-codex") or {}).get("expires")
    return None if expires is None else (expires / 1000 - time.time()) / 3600


def hours_until_stop() -> tuple[float, float] | None:
    """(hours the machine has been up, hours until it stops itself); None when no shutdown is scheduled.

    systemd keeps a scheduled shutdown in /run/systemd/shutdown/scheduled, its time as USEC, microseconds
    since the epoch. A number kept beside it would not do: after a restart it still counts from the last one.
    """
    scheduled = Path("/run/systemd/shutdown/scheduled")
    if not scheduled.is_file():
        return None
    fields = dict(line.split("=", 1) for line in scheduled.read_text().splitlines() if "=" in line)
    up = float(Path("/proc/uptime").read_text().split()[0]) / 3600
    return up, (int(fields["USEC"]) / 1e6 - time.time()) / 3600


NETWORK = "polyact-preflight"


def task_like_container(script: str, timeout: int) -> str | None:
    """What a shell script prints in a container on a network of its own, as a task's container is; None when it fails.

    Not the default bridge: a container there resolves names another way (the cloud's name server, copied
    into its resolv.conf), and a check there says nothing about the tasks.
    """
    subprocess.run(["docker", "network", "create", NETWORK], capture_output=True)
    try:
        command = ["docker", "run", "--rm", "--network", NETWORK, "ubuntu:24.04", "sh", "-c", script]
        return subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        subprocess.run(["docker", "network", "rm", NETWORK], capture_output=True)


def archive_seconds() -> float | None:
    """Seconds a task-like container takes to fetch the index of Ubuntu's package archive; None when it fails or takes over forty."""
    started = time.time()
    fetched = task_like_container("apt-get update -qq -o APT::Update::Error-Mode=any", 40)
    return None if fetched is None else time.time() - started


def names_asked_from_host() -> bool:
    """Whether Docker's resolver passes a task-like container's names on from the host's side.

    It must: the firewall of Harbor's egress sidecar rejects everything that is not TCP inside a task's
    network namespace, so a DNS server given to Docker ("dns" in daemon.json, asked from inside the
    container) answers nothing while a task's allowlist is in force, and no model call gets through.
    """
    resolv = task_like_container("cat /etc/resolv.conf", 20)
    return resolv is not None and "ExtServers: [host(" in resolv


def judge_forwarder() -> str | None:
    """The forwarder's address when a task-like container gets an answer from it; None when it does not.

    The address is JUDGE_BASE_URL in the graders' env file. The image has bash but no curl, so the request
    goes through bash's /dev/tcp.
    """
    env = Path.home() / ".polyact" / "judge-verifier.env"
    if not env.is_file():
        return None
    url = next((line.split("=", 1)[1].strip() for line in env.read_text().splitlines() if line.startswith("JUDGE_BASE_URL=")), "")
    host_port = url.split("://", 1)[-1].split("/", 1)[0]
    host, _, port = host_port.partition(":")
    if not host or not port.isdigit():
        return None
    request = f'exec 3<>/dev/tcp/{host}/{port} && printf "GET /health HTTP/1.0\\r\\n\\r\\n" >&3 && cat <&3'
    answer = task_like_container(f"bash -c '{request}'", 20)
    return host_port if answer is not None and '"ok":true' in answer else None


def processor() -> tuple[str, str]:
    """The machine's cloud (from DMI) and its processor's model name."""
    vendor = Path("/sys/class/dmi/id/sys_vendor")
    cloud = vendor.read_text().strip() if vendor.is_file() else "unknown"
    model = next(
        (line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")),
        "unknown",
    )
    return cloud, model


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min-hours", type=float, default=36, help="The login must be valid at least this long.")
    parser.add_argument("--min-free-gb", type=float, default=30, help="Free disk space needed, in GB.")
    parser.add_argument("--batch-hours", type=float, default=4, help="How long the batch about to start runs.")
    args = parser.parse_args()
    failed = False

    def report(ok: bool, text: str) -> None:
        nonlocal failed
        failed = failed or not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {text}")

    hours = login_hours_left()
    if hours is None:
        report(False, "login: no Codex login file")
    else:
        report(hours >= args.min_hours, f"login: valid for {hours:.0f} more hours (needs {args.min_hours:.0f})")

    free_gb = shutil.disk_usage(Path.home()).free / 1e9
    report(free_gb >= args.min_free_gb, f"disk: {free_gb:.0f} GB free (needs {args.min_free_gb:.0f})")

    daemon = Path("/etc/docker/daemon.json")
    pools = daemon.is_file() and "default-address-pools" in daemon.read_text()
    report(pools, "docker: address pools are widened" if pools else "docker: daemon.json has no default-address-pools")
    containers = [line for line in run("docker", "ps", "-a", "--format", "{{.Names}} {{.Status}}").splitlines() if line]
    running_jobs = run("pgrep", "-fc", "harbor run") or "0"
    # With no job running, every container that is left belongs to a job that was killed.
    stale = containers if running_jobs == "0" else []
    report(not stale, f"docker: {len(containers)} containers, {running_jobs} jobs running, {len(stale)} left behind")

    head = run("git", "rev-parse", "--short", "HEAD", cwd=REPO)
    committed = run("git", "log", "-1", "--format=%ct", cwd=REPO)
    dirty = run("git", "status", "--porcelain", "--untracked-files=no", cwd=REPO)
    tags = run("git", "tag", "--points-at", "HEAD", cwd=REPO).split()
    built = BUNDLE.is_file() and committed != "" and BUNDLE.stat().st_mtime >= int(committed)
    report(built, f"build: checkout {head}{' ' + ','.join(tags) if tags else ''}, bundle {'is newer' if built else 'is OLDER'}")
    report(dirty == "", "checkout: no local changes" if dirty == "" else "checkout: has local changes")

    stop = hours_until_stop()
    if stop is None:
        report(True, "machine: no limit on how long it runs")
    else:
        up, left = stop
        enough = left >= args.batch_hours
        remind = "" if up < (up + left) / 2 else "; REMINDER: past half its time, stop and start it between batches"
        report(enough, f"machine: up {up:.1f} h, stops itself in {left:.1f} h (the batch needs {args.batch_hours:.0f}){remind}")

    seconds = archive_seconds()
    report(seconds is not None, "packages: a container " + ("cannot fetch Ubuntu's package index" if seconds is None else f"fetches Ubuntu's package index in {seconds:.1f} s"))
    from_host = names_asked_from_host()
    report(from_host, "names: a task's container resolves through the host" if from_host else "names: Docker has a DNS server of its own; under a task's allowlist nothing will resolve")
    forwarder = judge_forwarder()
    report(forwarder is not None, f"judge: a task's container reaches the forwarder at {forwarder}" if forwarder else "judge: a task's container does not reach the forwarder (harbor/judge_forward.sh start)")

    cloud, model = processor()
    report(True, f"processor: {model} on {cloud}")

    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
