#!/bin/bash
# Set up a fresh Ubuntu 24.04 machine to run the jobs. Run it on the machine, as the login user (with sudo):
#
#   bash setup_machine.sh [hours after which the machine stops itself; default 12, 0 for no limit]
#
# What it leaves in the home folder is what the other scripts expect:
#   ~/harbor-venv                   Harbor, the pinned version
#   ~/SWE-bench_Pro-os/v2/tasks     SWE-bench Pro V2, the pinned commit
#   ~/tb/<version>/terminal-bench   Terminal-Bench
#   ~/polyact-node                  the Node that is uploaded into task containers (glibc and musl)
#   ~/polyact.git                   a bare repository to push the harness to; ~/polyact is its checkout
#   ~/runs                          the jobs' logs and results
#   ~/.polyact                      the Codex login
# Every step is skipped when its result is already there, so the script can be run again.
set -euo pipefail
STOP_AFTER=${1:-12}
NODE_VERSION=v22.23.5
HARBOR_VERSION=0.26.0
TB_VERSION=4.1.0
SWEBENCH_PRO_COMMIT=66f92766bba642462d4bbe5479e83f91f9211862

export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq
sudo apt-get install -y -qq docker.io docker-compose-v2 docker-buildx git python3-venv python3-pip curl
if ! command -v node >/dev/null; then
	curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - >/dev/null
	sudo apt-get install -y -qq nodejs
fi
sudo usermod -aG docker "$USER"
DOCKER_CONFIG_JSON='{"default-address-pools":[{"base":"10.200.0.0/14","size":24}]}'

# Docker's default address pools give about thirty networks; every task container takes one. Docker must
# NOT be given a DNS server of its own here ("dns"), see the next step.
if [ "$(cat /etc/docker/daemon.json 2>/dev/null)" != "$DOCKER_CONFIG_JSON" ]; then
	echo "$DOCKER_CONFIG_JSON" | sudo tee /etc/docker/daemon.json >/dev/null
	sudo systemctl restart docker
fi
sudo systemctl enable -q --now docker

# Ubuntu's own archive servers answer slowly or not at all at times. A task container that
# installs a package then fails or hangs: the harness's own setup (git, where the image has none), and a
# model's apt-get just the same. The cloud's regional mirror carries the same signed archive, so both names
# are pointed at it in /etc/hosts. A task container sees that: it is on a network of its own, where Docker's
# built-in resolver passes a name on to the host's resolver (127.0.0.53, which reads /etc/hosts), asking from
# the host's side. That only holds while Docker has no DNS server configured: with "dns" set, the question
# is sent from inside the container, where the firewall of Harbor's egress sidecar rejects everything that is
# not TCP, and no name resolves at all while a task's allowlist is in force. Only the default bridge and image
# builds use the cloud's name server
# and so the archive itself. preflight.py checks both things on a network like a task's before every batch.
MIRROR=$(grep -ho '[a-z0-9.-]*\.archive\.ubuntu\.com' /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list 2>/dev/null | head -1 || true)
if [ -n "$MIRROR" ] && ! grep -q ' archive.ubuntu.com' /etc/hosts; then
	getent ahostsv4 "$MIRROR" | awk '{print $1}' | sort -u | head -3 |
		sed 's/$/ archive.ubuntu.com security.ubuntu.com/' | sudo tee -a /etc/hosts >/dev/null
fi
sudo docker pull -q ubuntu:24.04 >/dev/null

mkdir -p ~/runs ~/.polyact ~/polyact-node
chmod 700 ~/.polyact

# The machine stops itself a fixed time after every start, so that a forgotten machine does not run on.
# preflight.py reads the scheduled shutdown from systemd and compares it with the batch about to start.
if [ "$STOP_AFTER" -gt 0 ]; then
	sudo tee /etc/systemd/system/polyact-stop.service >/dev/null <<EOF
[Unit]
Description=Stop this machine $STOP_AFTER hours after its start

[Service]
Type=oneshot
ExecStart=/sbin/shutdown -h +$((STOP_AFTER * 60))

[Install]
WantedBy=multi-user.target
EOF
	sudo systemctl daemon-reload
	sudo systemctl enable -q polyact-stop.service
	# Start it now only when no stop is scheduled yet (a scheduled one leaves this file).
	[ -f /run/systemd/shutdown/scheduled ] || sudo systemctl start polyact-stop.service
else
	sudo systemctl disable -q polyact-stop.service 2>/dev/null || true
	sudo shutdown -c 2>/dev/null || true
fi

[ -x ~/harbor-venv/bin/harbor ] || { python3 -m venv ~/harbor-venv && ~/harbor-venv/bin/pip install -q "harbor==$HARBOR_VERSION"; }

if [ ! -d ~/SWE-bench_Pro-os/v2/tasks ]; then
	git init -q ~/SWE-bench_Pro-os
	git -C ~/SWE-bench_Pro-os remote add origin https://github.com/scaleapi/SWE-bench_Pro-os
	git -C ~/SWE-bench_Pro-os fetch -q --depth 1 origin "$SWEBENCH_PRO_COMMIT"
	git -C ~/SWE-bench_Pro-os checkout -q FETCH_HEAD
fi

[ -d ~/tb/$TB_VERSION/terminal-bench ] ||
	~/harbor-venv/bin/harbor datasets download "terminal-bench/terminal-bench@$TB_VERSION" -o ~/tb/$TB_VERSION >/dev/null

cd ~/polyact-node
if [ ! -f node-linux-x64.tar.gz ]; then
	curl -fsSL -o SHASUMS256.txt "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt"
	curl -fsSL -O "https://nodejs.org/dist/$NODE_VERSION/node-$NODE_VERSION-linux-x64.tar.gz"
	grep " node-$NODE_VERSION-linux-x64.tar.gz" SHASUMS256.txt | sha256sum -c - >/dev/null
	mv "node-$NODE_VERSION-linux-x64.tar.gz" node-linux-x64.tar.gz
fi
if [ ! -f node-linux-x64-musl.tar.gz ]; then
	curl -fsSL -o SHASUMS256-musl.txt "https://unofficial-builds.nodejs.org/download/release/$NODE_VERSION/SHASUMS256.txt"
	curl -fsSL -O "https://unofficial-builds.nodejs.org/download/release/$NODE_VERSION/node-$NODE_VERSION-linux-x64-musl.tar.gz"
	grep " node-$NODE_VERSION-linux-x64-musl.tar.gz" SHASUMS256-musl.txt | sha256sum -c - >/dev/null
	mv "node-$NODE_VERSION-linux-x64-musl.tar.gz" node-linux-x64-musl.tar.gz
fi

[ -d ~/polyact.git ] || { git init -q --bare ~/polyact.git && git -C ~/polyact.git symbolic-ref HEAD refs/heads/main; }

echo "docker $(docker --version 2>/dev/null | cut -d' ' -f3) node $(node -v) harbor $(~/harbor-venv/bin/pip show harbor | sed -n 's/^Version: //p')"
echo "tasks: SWE-bench Pro $(ls ~/SWE-bench_Pro-os/v2/tasks | wc -l), Terminal-Bench $(ls ~/tb/$TB_VERSION/terminal-bench | wc -l)"
echo "stops itself after: ${STOP_AFTER} h (0 = never)"
df -h / | tail -1
