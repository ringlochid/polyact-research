# Helpers of the reference scripts of the grafana session. An instance has a name: its files are in /tmp/<name>
# (grafana.ini, provisioning/, data/, grafana.log) and it listens on the port given when it is started. The
# repository is not touched: the binary is /app/bin/grafana, and --homepath /app only reads conf/defaults.ini and
# the built frontend.
#   gconf <name> <port>          writes /tmp/<name>/grafana.ini (if not there) and the directories
#   gstart <name> <port> [args]  starts the instance in the background and waits until its API answers
#   gstop <name> [signal]        stops it (TERM by default) and waits until the process is gone
#   api <port> <method> <path> [json body]    calls the HTTP API as admin; prints the status code and the body
#   js '<expression over d>'     reads "<status> <json>" or JSON on standard input into d and prints the expression
#   poll <seconds> <command...>  runs the command every half second until it succeeds; fails after the seconds
#   glog <name> <pattern> [n]    the last n log lines that match, without their time stamps
G=/app/bin/grafana
gconf() {
	local n=$1 p=$2
	mkdir -p /tmp/$n/provisioning/dashboards /tmp/$n/provisioning/datasources /tmp/$n/provisioning/plugins /tmp/$n/provisioning/alerting /tmp/$n/provisioning/access-control /tmp/$n/data
	[ -e /tmp/$n/grafana.ini ] || printf '[server]\nhttp_port = %s\n[paths]\ndata = /tmp/%s/data\nlogs = /tmp/%s/data/log\nplugins = /tmp/%s/data/plugins\nprovisioning = /tmp/%s/provisioning\n[analytics]\nreporting_enabled = false\ncheck_for_updates = false\ncheck_for_plugin_updates = false\n[plugins]\npreinstall_disabled = true\n' $p $n $n $n $n > /tmp/$n/grafana.ini
}
gpid() { pgrep -n -f "grafana server --homepath /app --config /tmp/$1/grafana.ini"; }
gstart() {
	local n=$1 p=$2 mark
	gconf $n $p
	mark=$(( $(cat /tmp/$n/grafana.log 2>/dev/null | wc -l) + 1 ))
	( cd /app; setsid nohup $G server --homepath /app --config /tmp/$n/grafana.ini "${@:3}" >> /tmp/$n/grafana.log 2>&1 < /dev/null & )
	sleep 0.3
	for i in $(seq 1 120); do
		# The API answers a little before the provisioning of the start is done: wait for that too.
		if curl -s -o /dev/null -m 2 http://127.0.0.1:$p/api/health; then
			poll 20 sh -c "tail -n +$mark /tmp/$n/grafana.log | grep -q 'finished to provision dashboards'"
			return 0
		fi
		[ -n "$(gpid $n)" ] || { echo "instance $n ended while starting"; return 1; }
		sleep 0.5
	done
	echo "instance $n did not answer in 60 s"; return 1
}
gstop() {
	local n=$1 s=${2:-TERM} pid
	pid=$(gpid $n); [ -n "$pid" ] || return 0
	kill -$s $pid 2>/dev/null
	for i in $(seq 1 120); do alive $pid || return 0; sleep 0.25; done
	kill -KILL $pid 2>/dev/null; sleep 1
}
# A process that has ended stays in the process table of the container as a zombie (nothing reaps it), and
# kill -0 still succeeds on it: look at its state instead.
alive() { [ -r /proc/$1/status ] && ! grep -q '^State:[[:space:]]*Z' /proc/$1/status; }
api() {
	local p=$1 m=$2 path=$3 body=${4:-}
	if [ -n "$body" ]; then curl -s -m 20 -u admin:admin -X $m -H 'Content-Type: application/json' -d "$body" -w '\n%{http_code}' http://127.0.0.1:$p$path
	else curl -s -m 20 -u admin:admin -X $m -w '\n%{http_code}' http://127.0.0.1:$p$path; fi | awk '{ lines[NR] = $0 } END { printf "%s  ", lines[NR]; for (i = 1; i < NR; i++) printf "%s", lines[i]; print "" }'
}
js() { node -e 'let s = ""; process.stdin.on("data", (c) => s += c).on("end", () => { let d; try { d = JSON.parse(s.replace(/^\d+\s+/, "")); } catch (e) { console.log("not JSON: " + s.slice(0, 200)); return; } console.log(eval(process.argv[1])); });' "$1"; }
poll() { local secs=$1; shift; for i in $(seq 1 $((secs * 2))); do "$@" > /dev/null 2>&1 && return 0; sleep 0.5; done; return 1; }
glog() { grep -E "$2" /tmp/$1/grafana.log | sed -E 's/ t=[0-9T:.Z+-]+//' | cut -c1-${4:-260} | tail -${3:-3}; }
# A dashboard file: dash <uid> <title> [panel title]. With an empty uid the file has no uid.
dash() {
	if [ -n "$1" ]; then printf '{"uid": "%s", "title": "%s", "schemaVersion": 39, "panels": [{"id": 1, "type": "text", "title": "%s", "gridPos": {"h": 4, "w": 12, "x": 0, "y": 0}}]}\n' "$1" "$2" "${3:-panel}"
	else printf '{"title": "%s", "schemaVersion": 39, "panels": [{"id": 1, "type": "text", "title": "%s", "gridPos": {"h": 4, "w": 12, "x": 0, "y": 0}}]}\n' "$2" "${3:-panel}"; fi
}
# One dashboard, as the API gives it: show <port> <uid>
show() { api $1 GET "/api/dashboards/uid/$2" | js 'd.dashboard ? JSON.stringify({id: d.dashboard.id, version: d.dashboard.version, title: d.dashboard.title, panel: d.dashboard.panels && d.dashboard.panels[0] ? d.dashboard.panels[0].title : undefined, folder: d.meta.folderTitle, provisioned: d.meta.provisioned, file: d.meta.provisionedExternalId}) : JSON.stringify(d)'; }
# The same without the id (ids differ from run to run once dashboards have been deleted and created again).
shown() { show $1 $2 | sed -E 's/"id":[0-9]+,//'; }
# One field of it: field <port> <uid> <expression over d>, empty when the dashboard is not there
field() { api $1 GET "/api/dashboards/uid/$2" | js "d.dashboard ? ($3) : ''"; }
# Everything the search finds: folders and dashboards with their folder. Generated uids are not printed.
list() { api $1 GET '/api/search?query=' | js 'd.length ? d.map(x => (x.type === "dash-folder" ? "folder " + x.title : "dashboard " + (x.uid.length > 12 ? "(generated uid)" : x.uid) + " \"" + x.title + "\" in " + (x.folderTitle || "General"))).join(" | ") : "(nothing)"'; }
# The file provider of the provisioned dashboards of instance ga: provider <name> <folder> [extra line]
provider() { printf 'apiVersion: 1\nproviders:\n  - name: %s\n    folder: %s\n    type: file\n    updateIntervalSeconds: 10\n%s    options:\n      path: %s\n' "$1" "$2" "${3:+    $3
}" "${4:-/tmp/ga/dashboards}" > /tmp/ga/provisioning/dashboards/team.yaml; }
