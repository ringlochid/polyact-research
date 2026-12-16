#!/bin/bash
# The QnA judge through the Codex subscription on a machine: judge_forward.ts, and the env file that points the
# graders at it.
#
#   judge_forward.sh start    start the forwarder unless it answers already; write the graders' env file
#   judge_forward.sh status   whether it answers, where, and how many calls took which route
#
# ~/.polyact/judge.env keeps the judge's settings (JUDGE_MODEL, JUDGE_REASONING_EFFORT, JUDGE_VOTES) and the API
# key, which the forwarder uses only when the subscription does not answer. Harbor is given
# ~/.polyact/judge-verifier.env instead (benchmarks.sh): the same settings, this machine's forwarder as
# JUDGE_BASE_URL and a token of this machine as JUDGE_API_KEY, and no API key. A QnA task fills its grader's
# environment from these names ([verifier.env] in its task.toml), and its verifier runs on the public network,
# so the grader reaches the forwarder at the machine's own address. The forwarder listens on that address
# only; the cloud firewalls keep its port closed from outside.
set -euo pipefail
R=$(cd "$(dirname "$0")" && pwd)
SECRETS=$HOME/.polyact
PORT=${POLYACT_JUDGE_PORT:-18190}
TOKEN_FILE=$SECRETS/judge-token
VERIFIER_ENV=$SECRETS/judge-verifier.env
LOG=$HOME/runs/judge-forward.jsonl
# The address of the default route: what a container reaches the machine at, whatever network it is on.
ADDRESS=$(ip route get 1.1.1.1 | awk '{for (i = 1; i < NF; i++) if ($i == "src") print $(i + 1)}')
[ -n "$ADDRESS" ] || { echo "judge_forward: no address of the default route" >&2; exit 2; }
healthy() { curl -fsS -m 5 "http://$ADDRESS:$PORT/health" > /dev/null 2>&1; }

case "${1:-}" in
start)
	[ -f "$SECRETS/judge.env" ] || { echo "judge_forward: no $SECRETS/judge.env" >&2; exit 2; }
	mkdir -p "$HOME/runs"
	if [ ! -s "$TOKEN_FILE" ]; then
		(umask 077 && head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$TOKEN_FILE")
	fi
	# The settings without any key or address, then this machine's forwarder and token.
	(
		umask 077
		grep -vE '^[[:space:]]*(export[[:space:]]+)?(OPENAI_API_KEY|OPENAI_API_BASE|JUDGE_API_KEY|JUDGE_FALLBACK_API_KEY|JUDGE_BASE_URL)[[:space:]]*=' "$SECRETS/judge.env" || true
		echo "JUDGE_BASE_URL=http://$ADDRESS:$PORT/v1"
		echo "JUDGE_API_KEY=$(cat "$TOKEN_FILE")"
	) > "$VERIFIER_ENV.tmp"
	mv "$VERIFIER_ENV.tmp" "$VERIFIER_ENV"
	if ! healthy; then
		cd "$R/.."
		PI_CODING_AGENT_DIR=$SECRETS setsid nohup node --import ./packages/coding-agent/src/experimental/source-resolver.ts \
			harbor/judge_forward.ts --listen "$ADDRESS:$PORT" --token-file "$TOKEN_FILE" --api-env "$SECRETS/judge.env" \
			--log "$LOG" < /dev/null >> "$HOME/runs/judge-forward.out" 2>&1 &
		for _ in $(seq 1 60); do
			healthy && break
			sleep 1
		done
	fi
	healthy || { echo "judge_forward: the forwarder does not answer (~/runs/judge-forward.out)" >&2; exit 1; }
	echo "judge forwarder at $ADDRESS:$PORT"
	;;
status)
	if healthy; then echo "judge forwarder at $ADDRESS:$PORT answers"; else echo "judge forwarder at $ADDRESS:$PORT does not answer"; fi
	[ -f "$LOG" ] && grep -o '"route":"[a-z]*"' "$LOG" | sort | uniq -c
	;;
*)
	echo "usage: judge_forward.sh start|status" >&2
	exit 2
	;;
esac
