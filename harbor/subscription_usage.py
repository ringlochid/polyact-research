"""Print how much of the Codex subscription's usage windows is used, to log before and after a batch of jobs.

Asks the endpoint the Codex client itself uses for its usage bar. Prints the usage windows only: never the
token, the account or anything else from the login file or the reply.

Usage: python3 harbor/subscription_usage.py
Environment: POLYACT_AUTH_FILE (default ~/.polyact/auth.json).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path

USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"


def main() -> None:
    path = Path(os.environ.get("POLYACT_AUTH_FILE", Path.home() / ".polyact" / "auth.json"))
    entry = json.loads(path.read_text()).get("openai-codex")
    if not entry:
        raise SystemExit("no Codex login in the login file")
    headers = {"Authorization": f"Bearer {entry['access']}", "User-Agent": "codex-cli"}
    account = entry.get("accountId") or entry.get("account_id")
    if account:
        headers["chatgpt-account-id"] = account
    with urllib.request.urlopen(urllib.request.Request(USAGE_URL, headers=headers), timeout=30) as reply:
        body = json.load(reply)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    print(f"{stamp}  rate_limit = {json.dumps(body.get('rate_limit'))}")


if __name__ == "__main__":
    main()
