#!/bin/bash
# C1: where a setting of a running instance comes from. Instance gc (port 3103), its ini in /tmp/gc/grafana.ini;
# the later scripts go on with the instance, the ini and its data.
. "$(dirname "$0")/lib.sh"
N=gc; P=3103
rm -rf /tmp/$N; gconf $N $P
cat "$(dirname "$0")/c1.ini" >> /tmp/$N/grafana.ini
printf 'from-the-file\n' > /tmp/$N/secret.txt
KEYS='["dashboards/versions_to_keep", "dashboards/min_refresh_interval", "users/default_theme", "users/home_page", "users/viewers_can_edit", "ours.eu/region", "ours.eu/zone", "smtp/user"]'
eff() { api $P GET /api/admin/settings | js "$KEYS.map(k => k.replace('/', ' ') + '=' + JSON.stringify((d[k.split('/')[0]] || {})[k.split('/')[1]])).join('  ')"; }
overrides() { grep -E 'Config overridden' /tmp/$N/grafana.log | sed -E 's/ t=[0-9T:.Z+-]+//; s/logger=settings level=info //' | sort -u | cut -c1-200 | sed 's/^/      /'; }
run() { : > /tmp/$N/grafana.log; if gstart $N $P "$@"; then echo "    in effect: $(eff)"; else echo "    the instance did not start: $(grep -E 'level=error|Error|error:' /tmp/$N/grafana.log | sed -E 's/ t=[0-9T:.Z+-]+//' | tail -1 | cut -c1-260)"; fi; }

echo "== E1. the ini of the instance, and what is in effect with nothing else set"
sed 's/^/    /' /tmp/$N/grafana.ini
echo "  defaults in /app/conf/defaults.ini: $(grep -E '^(versions_to_keep|min_refresh_interval|default_theme|home_page|viewers_can_edit) ' /app/conf/defaults.ini | tr '\n' ';')"
export MY_REFRESH=42s MY_HOME=/d/home
echo "  started with MY_REFRESH=42s MY_HOME=/d/home in the environment:"; run
api $P POST /api/dashboards/db '{"dashboard": {"uid": "keep", "title": "Keep me", "schemaVersion": 39, "panels": []}}' > /dev/null
echo "  (a dashboard with the uid keep saved, to recognise this instance's data later: $(api $P GET /api/dashboards/uid/keep | js '"version " + d.dashboard.version'))"
gstop $N

echo "== E2. GF_ variables"
export GF_DASHBOARDS_VERSIONS_TO_KEEP=9 GF_USERS_DEFAULT_THEME=dark GF_USERS_VIEWERS_CAN_EDIT=true GF_OURS_EU_REGION=us GF_OURS_EU_ZONE=b GF_BRAND_NEW_KEY=1
echo "  GF_DASHBOARDS_VERSIONS_TO_KEEP=9 GF_USERS_DEFAULT_THEME=dark GF_USERS_VIEWERS_CAN_EDIT=true GF_OURS_EU_REGION=us GF_OURS_EU_ZONE=b GF_BRAND_NEW_KEY=1:"; run
echo "    a section brand_new in the settings: $(api $P GET /api/admin/settings | js 'JSON.stringify(d.brand_new)')"
echo "    the log about overrides:"; overrides; gstop $N

echo "== E3. cfg: arguments on the command line, with the same GF_ variables still set"
echo "  cfg:dashboards.versions_to_keep=11 cfg:default.users.default_theme=system cfg:users.home_page=/cli cfg:ours.eu.zone=c:"; run cfg:dashboards.versions_to_keep=11 cfg:default.users.default_theme=system cfg:users.home_page=/cli cfg:ours.eu.zone=c
echo "    the log about overrides:"; overrides; gstop $N
unset GF_DASHBOARDS_VERSIONS_TO_KEEP GF_USERS_DEFAULT_THEME GF_USERS_VIEWERS_CAN_EDIT GF_OURS_EU_REGION GF_OURS_EU_ZONE GF_BRAND_NEW_KEY
echo "  the GF_ variables unset; cfg:default.users.default_theme=system cfg:default.users.viewers_can_edit=true:"; run cfg:default.users.default_theme=system cfg:default.users.viewers_can_edit=true; gstop $N

echo "== E4. values that are not what the setting expects"
export GF_DASHBOARDS_VERSIONS_TO_KEEP=many GF_USERS_VIEWERS_CAN_EDIT=maybe GF_USERS_DEFAULT_THEME=purple
echo "  GF_DASHBOARDS_VERSIONS_TO_KEEP=many GF_USERS_VIEWERS_CAN_EDIT=maybe GF_USERS_DEFAULT_THEME=purple:"; run
echo "    warnings or errors of the settings logger: $(grep -c -E 'logger=settings.*level=(warn|error)' /tmp/$N/grafana.log)"; gstop $N
unset GF_DASHBOARDS_VERSIONS_TO_KEEP GF_USERS_VIEWERS_CAN_EDIT GF_USERS_DEFAULT_THEME

echo "== E4b. values with ';' or '#' in them, in the ini"
cp /tmp/$N/grafana.ini /tmp/$N/grafana.ini.keep
printf '[ours.semi]\nplain = eu;west\nhash = eu#west\nspaced = eu ; west\ndouble = "eu;west"\nsingle = %seu;west%s\ntriple = """eu;west"""\n' "'" "'" >> /tmp/$N/grafana.ini
gstart $N $P; echo "  in the ini: $(sed -n '/^\[ours.semi\]/,$p' /tmp/$N/grafana.ini | tr '\n' ' ')"
echo "  in effect: $(api $P GET /api/admin/settings | js 'JSON.stringify(d["ours.semi"])')" ; gstop $N
cp /tmp/$N/grafana.ini.keep /tmp/$N/grafana.ini; rm /tmp/$N/grafana.ini.keep

echo "== E5. the variables and the file that the ini refers to are missing"
unset MY_REFRESH MY_HOME
echo "  MY_REFRESH and MY_HOME not set:"; run
echo "    warnings or errors of the settings logger: $(grep -c -E 'logger=settings.*level=(warn|error)' /tmp/$N/grafana.log)"; gstop $N
mv /tmp/$N/secret.txt /tmp/$N/secret.away
echo "  the file of \$__file{...} is missing:"; run; gstop $N
mv /tmp/$N/secret.away /tmp/$N/secret.txt

echo "== E6. what is left for the next questions"
export MY_REFRESH=42s MY_HOME=/d/home
run; echo "  the instance runs on port $P with its data in /tmp/$N/data: keep is $(api $P GET /api/dashboards/uid/keep | js 'd.dashboard ? "there, version " + d.dashboard.version : JSON.stringify(d)')"
