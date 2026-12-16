#!/bin/bash
# Reference for B1: recipient rewriting rules (replace_rcpt) in a relay. Its own lab, /tmp/lab/rw, with maddy on
# 2555 and a next server on 2556; nothing of the other questions is used. About 15 seconds.
. "$(dirname "$0")/lib.sh"
exec > >(tee "$EVIDENCE/b1.txt") 2>&1
R=$LAB/rw
pkill -9 -f "maddy -config $R/" 2> /dev/null; pkill -f "downstream.py 2556" 2> /dev/null
rm -rf $R; mkdir -p $R
nohup python3 "$SRC/lab/downstream.py" 2556 $R/down > $R/down.out 2>&1 &
disown
cat > $R/rules <<'EOF'
replace_rcpt /(.+)\+(.+)@(.+)/ $1@$3
replace_rcpt /(.+)@old-staff.test/ $1@staff.test
replace_rcpt jobs@staff.test hr@staff.test
replace_rcpt postmaster postmaster@staff.test
EOF
cat > $R/maddy.conf <<EOF
state $R/state
runtime $R/run
hostname mx.lab.test
tls off
debug yes

smtp tcp://127.0.0.1:2555 {
    modify {
$(sed 's/^/        /' $R/rules)
    }
    default_source {
        default_destination {
            deliver_to smtp_downstream tcp://127.0.0.1:2556 {
                attempt_starttls no
            }
        }
    }
}
EOF
nohup /app/maddy -config $R/maddy.conf >> $R/maddy.log 2>&1 &
disown
sleep 2
# goes <rcpt>[,<rcpt>...]: sends one message and prints the recipients the next server was given for it.
goes() {
	local before reply after
	before=$(grep -c '"stored"' $R/down/log.jsonl 2> /dev/null); before=${before:-0}
	reply=$(python3 "$SRC/lab/client.py" --port 2555 --quiet "MSG x@out.test $1 t" 2>&1 | sed -E 's/^started +[0-9.]+s +ended +[0-9.]+s +//')
	sleep 0.3
	after=$(grep -c '"stored"' $R/down/log.jsonl 2> /dev/null); after=${after:-0}
	if [ "$after" -gt "$before" ]; then
		printf '%-44s handed on for: %s\n' "$1" "$(grep '"stored"' $R/down/log.jsonl | tail -1 | python3 -c "import json,sys; print(' , '.join(json.loads(sys.stdin.read())['rcpts']))")"
	else
		printf '%-44s nothing handed on (%s)\n' "$1" "$reply"
	fi
}

section "B1.E0 the rules"
sed -n '/^smtp/,$p' $R/maddy.conf

section "B1.E1 the plus rule"
for r in anna+news@staff.test anna@staff.test Anna+News@Staff.Test anna+a+b@staff.test anna+news@elsewhere.test; do goes "$r"; done

section "B1.E2 the old domain, and more than one rule on one address"
for r in anna@old-staff.test Anna@OLD-Staff.Test jobs@old-staff.test jobs+x@old-staff.test anna@very-old-staff.test; do goes "$r"; done

section "B1.E3 the two rules for single addresses"
for r in jobs@staff.test JOBS@Staff.Test hr@staff.test postmaster POSTMASTER postmaster@elsewhere.test postmaster@staff.test; do goes "$r"; done

section "B1.E4 several recipients in one message"
goes anna@staff.test,bob@staff.test
goes anna@staff.test,anna+x@staff.test
goes jobs@staff.test,hr@staff.test,jobs@old-staff.test
echo "-- the next server's record of the last message's envelope:"
last=$(ls -t $R/down/msg-*.json | head -1)
cat "$last"

section "B1.E5 the message itself as the next server got it"
goes anna+news@staff.test,jobs@old-staff.test
last=$(ls -t $R/down/msg-*.eml | head -1)
cat "$last"
echo "-- maddy's log for that message (RCPT lines):"
grep -v '^\[debug\]' $R/maddy.log | grep 'RCPT' | tail -2 | cut -c1-200

section "B1 done"
now
pkill -f "downstream.py 2556"; pkill -9 -f "maddy -config $R/"
