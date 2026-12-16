# Helpers of the reference scripts of the sftpgo session. An instance has a name: its config directory is /tmp/<name> (sftpgo.json,
# sftpgo.db, the host key, sftpgo.log, backups/), and it listens on the SFTP and HTTP ports given when it is made.
#   sbuild                        builds the server once, to /tmp/sftpgo-bin/sftpgo (the repository is not changed)
#   sconf <name> <sftp> <http>    writes /tmp/<name>/sftpgo.json (if not there) and an initialised SQLite database
#   sstart <name>                 starts the instance in the background and waits until its REST API answers
#   sstop <name> [signal]         stops it and waits until the process is gone
#   rest <http port> <method> <path> [json body]   calls the REST API; prints the status code and the body
#   js '<expression over d>'      reads "<status> <json>" or JSON on standard input into d and prints the expression
#   sf <sftp port> <user> <password> <<< 'batch commands'    runs an sftp batch as that user; prints what sftp prints
B=/tmp/sftpgo-bin/sftpgo
sbuild() { [ -x $B ] || ( mkdir -p /tmp/sftpgo-bin && cd /app && GOFLAGS=-mod=mod GOPROXY=off go build -o $B . 2> /tmp/sftpgo-bin/build.log ); }
sdb() { rm -f "$1"; for f in ${2:-/app/sql/sqlite/*.sql}; do sqlite3 "$1" < "$f"; done; }
sconf() {
	local n=$1 sp=$2 hp=$3
	mkdir -p /tmp/$n/backups
	[ -e /tmp/$n/sftpgo.json ] || sed -e "s/\"bind_port\": 2022/\"bind_port\": $sp/; s/\"bind_port\": 8080/\"bind_port\": $hp/; s#\"templates_path\": \"templates\"#\"templates_path\": \"/app/templates\"#; s#\"static_files_path\": \"static\"#\"static_files_path\": \"/app/static\"#" /app/sftpgo.json > /tmp/$n/sftpgo.json
	[ -e /tmp/$n/sftpgo.db ] || sdb /tmp/$n/sftpgo.db
	echo $hp > /tmp/$n/http-port; echo $sp > /tmp/$n/sftp-port
}
spid() { pgrep -n -f "sftpgo serve --config-dir /tmp/$1\$"; }
alive() { [ -r /proc/$1/status ] && ! grep -q '^State:[[:space:]]*Z' /proc/$1/status; }
sstart() {
	local n=$1 hp; hp=$(cat /tmp/$n/http-port)
	( cd /tmp/$n; setsid nohup $B serve --config-dir /tmp/$n >> /tmp/$n/stdout.log 2>&1 < /dev/null & )
	# The REST API answers first; the SFTP port opens only after the host key is loaded (or made, at the first start).
	for i in $(seq 1 240); do
		curl -s -o /dev/null -m 2 http://127.0.0.1:$hp/api/v1/version && nc -z 127.0.0.1 $(cat /tmp/$n/sftp-port) 2>/dev/null && return 0
		sleep 0.25
	done
	echo "instance $n does not answer"; tail -3 /tmp/$n/sftpgo.log | cut -c1-300; return 1
}
sstop() {
	local n=$1 s=${2:-TERM} pid; pid=$(spid $n); [ -n "$pid" ] || return 0
	kill -$s $pid 2>/dev/null
	for i in $(seq 1 60); do alive $pid || return 0; sleep 0.25; done
	kill -KILL $pid 2>/dev/null; sleep 0.5
}
rest() {
	local p=$1 m=$2 path=$3 body=${4:-}
	if [ -n "$body" ]; then curl -s -m 20 -X $m -H 'Content-Type: application/json' -d "$body" -w '\n%{http_code}' http://127.0.0.1:$p$path
	else curl -s -m 20 -X $m -w '\n%{http_code}' http://127.0.0.1:$p$path; fi | awk '{ lines[NR] = $0 } END { printf "%s  ", lines[NR]; for (i = 1; i < NR; i++) printf "%s", lines[i]; print "" }'
}
js() { python3 -c 'import json, sys, re
s = sys.stdin.read()
try:
    d = json.loads(re.sub(r"^\d+\s+", "", s))
except Exception:
    print("not JSON: " + s[:200]); sys.exit()
print(eval(sys.argv[1]))' "$1"; }
sf() { sshpass -p "$3" sftp -q -P $1 -o BatchMode=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o HostKeyAlgorithms=+ssh-rsa -o PreferredAuthentications=password -b - $2@127.0.0.1 2>&1; }
# What sftp printed for a batch, without the echoed commands: sfq <port> <user> <password> <<< 'commands'
sfq() { sf "$@" | grep -v '^sftp>' | sed 's/[[:space:]]*$//' | tr '\n' ';' | sed 's/;$//'; }
# Owner, group and mode of paths as numbers: owners <path>...
owners() { for f in "$@"; do if [ -e "$f" ]; then stat -c '%A %u:%g %n' "$f"; else echo "(not there) $f"; fi; done | tr '\n' ';' | sed 's/;$//'; }
# Some fields of one user or of all users: user <http port> <id> ; users <http port>
user() { rest $1 GET /api/v1/user/$2 | js '{k: d[k] for k in ("id", "status", "username", "home_dir", "uid", "gid", "max_sessions", "permissions") if k in d} if "username" in d else d'; }
users() { rest $1 GET /api/v1/user | js '[(u["id"], u["username"]) for u in d] if isinstance(d, list) else d'; }
# The last lines of an instance's log that match, without times, addresses and ids: slog <name> <pattern> [n]
slog() { grep -E "$2" /tmp/$1/sftpgo.log | sed -E 's/"time":"[^"]*",//; s/"connection_id":"[^"]*",//; s/"request_id":"[^"]*",//; s/"remote_addr":"[^"]*",//; s/"client_ip":"[^"]*",//; s/"elapsed_ms":[0-9]+//' | tail -${3:-2} | cut -c1-${4:-300}; }
# The same as sf but with what the client says when it is turned away: sfv <port> <user> <password> <<< 'commands'
sfv() { sshpass -p "$3" sftp -P $1 -o BatchMode=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o HostKeyAlgorithms=+ssh-rsa -o PreferredAuthentications=password -o NumberOfPasswordPrompts=1 -b - $2@127.0.0.1 2>&1 | grep -v -E '^sftp>|Permanently added|^Connected to' | sed 's/@127.0.0.1//; s/[[:space:]]*$//' | tr -s '\n' ';' | sed 's/;$//'; }
