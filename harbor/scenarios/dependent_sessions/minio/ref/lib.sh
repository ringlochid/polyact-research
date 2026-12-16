#!/bin/bash
# Helpers of the reference scripts: build mc from the module cache, run a single-drive server in a directory of
# its own, talk to it with mc and with signed curl requests, run a webhook receiver.
export MINIO_ROOT_USER=labadmin MINIO_ROOT_PASSWORD=labsecret123
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
MC=/tmp/mc-bin/mc
mcbuild() {
	[ -x $MC ] && return 0
	rm -rf /tmp/mc-build; mkdir -p /tmp/mc-build /tmp/mc-bin; (
		cd /tmp/mc-build
		sed 's#^module github.com/minio/minio#module mcbuild#' /app/go.mod > go.mod; cp /app/go.sum .
		printf 'package main\n\nimport (\n\t"os"\n\n\tmc "github.com/minio/mc/cmd"\n)\n\nfunc main() {\n\tif e := mc.Main(os.Args); e != nil {\n\t\tos.Exit(1)\n\t}\n}\n' > main.go
		GOFLAGS=-mod=mod GOPROXY=off GOSUMDB=off go build -o $MC . 2>&1 | tail -5
	)
}
alive() { grep -q '^State:.[RSD]' /proc/$1/status 2>/dev/null; }
# mstart <directory> <port> [VAR=value ...] : data in <directory>/data, log in <directory>/server.log, console on port + 10
mstart() {
	local d=$1 p=$2; shift 2; mkdir -p $d/data
	( cd $d; env "$@" setsid nohup /app/minio server $d/data --address 127.0.0.1:$p --console-address 127.0.0.1:$((p + 10)) >> $d/server.log 2>&1 < /dev/null & echo $! > $d/pid )
	for i in $(seq 1 100); do curl -s -o /dev/null -m 1 http://127.0.0.1:$p/minio/health/live && break; alive $(cat $d/pid) || break; sleep 0.2; done
	export MC_CONFIG_DIR=$d/mc; P=$p; D=$d
	$MC alias set m http://127.0.0.1:$p ${ROOTU:-$MINIO_ROOT_USER} ${ROOTP:-$MINIO_ROOT_PASSWORD} > /dev/null 2>&1
}
mstop() { local pid=$(cat $1/pid 2>/dev/null); [ -n "$pid" ] && kill $pid 2>/dev/null; for i in $(seq 1 100); do alive $pid || break; sleep 0.1; done; }
# use <directory> <port> : talk to a server that is already running
use() { export MC_CONFIG_DIR=$1/mc; P=$2; D=$1; }
m() { $MC --no-color "$@" 2>&1 | grep -v '^$'; }
restart() { $MC --no-color admin service restart m --json 2>&1 | grep -o '"status":"[a-z]*"' | head -1; sleep 3; }
# s3 <method> <path and query> [curl arguments] : a signed request; prints the status line, the x-amz headers and the body
s3() {
	local meth=$1 path=$2; shift 2
	curl -s -i -m 20 --aws-sigv4 "aws:amz:${REGION:-us-east-1}:s3" -u $MINIO_ROOT_USER:$MINIO_ROOT_PASSWORD -X $meth "$@" "http://127.0.0.1:$P$path" | tr -d '\r' |
		grep -v -i '^\(accept-ranges\|content-security\|server:\|strict-transport\|vary\|x-content-type\|x-xss\|x-amz-request-id\|x-amz-id-2\|x-ratelimit\|date:\|x-minio-deployment\|content-type\|content-length\|last-modified\|etag\)' | grep -v '^$' |
		sed -E 's/<\?xml[^>]*>//; s/<RequestId>.*<\/HostId>//; s/<Resource>[^<]*<\/Resource>//; s/ xmlns="[^"]*"//' | grep -v '^$' | sed 's/^/    /'
}
vs() { m ls --versions "$@" | sed -E 's/^\[[^]]*\] */  /'; }
arns() { $MC --no-color admin info --json m 2>/dev/null | python3 -c 'import json,sys; v = json.load(sys.stdin)["info"].get("sqsARN"); print(sorted(v) if v else v)'; }
# hook <port> : a receiver that logs to $D/hook.log and answers as $D/mode says (ok, fail, slow)
hook() { echo ${2:-ok} > $D/mode; touch $D/hook.log; ( setsid nohup python3 $HERE/hook.py $1 $D/hook.log $D/mode > $D/hook.out 2>&1 < /dev/null & echo $! > $D/hook.pid ); for i in $(seq 1 50); do nc -z 127.0.0.1 $1 2>/dev/null && break; sleep 0.1; done; }
unhook() { kill $(cat $D/hook.pid 2>/dev/null) 2>/dev/null; sleep 0.4; }
# got [seconds] : what the receiver got since the last call
got() { sleep ${1:-1.5}; if [ -s $D/hook.log ]; then sed 's/^/    received: /' $D/hook.log; else echo "    received: nothing"; fi; : > $D/hook.log; }
# The identifiers of versions differ from run to run: ids.py gives them names in the order in which they appear.
ids() { python3 $HERE/ids.py; }
