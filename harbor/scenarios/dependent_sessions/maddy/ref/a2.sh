#!/bin/bash
# Reference for A2: the mailboxes administered with maddyctl while maddy runs and a client is connected, and the
# same after maddy was stopped, and after it was killed. Goes on with the instance, the accounts and the mail A1
# left. About a minute, of which about 50 seconds are waits for the watching client and for maddy to start.
#
# Every change is made several times: whether a change made with maddyctl reaches the connected client is not the
# same every time even when everything is in order (maddyctl sometimes ends before it has passed the change on, and
# then prints "IMAP update pipe push failed"), so which of the changes reach the client differs from run to run.
. "$(dirname "$0")/mbox.sh"
exec > >(tee "$EVIDENCE/a2.txt") 2>&1
mbox_alive || { echo "the instance of A1 is not running"; exit 1; }
ctl_remove() { $CTL imap-msgs remove --cfg-block local_mailboxes -y "$1@staff.test" INBOX "$2" 2>&1 | cut -c1-220; }
ctl_add() { printf 'From: admin@staff.test\r\nSubject: %s\r\n\r\nadded with maddyctl\r\n' "$2" | $CTL imap-msgs add --cfg-block local_mailboxes "$1@staff.test" INBOX 2>&1 | sed -E 's/^([0-9]+)$/maddyctl printed: \1/' | cut -c1-220; }
# removals <n>: maddyctl removes message 1 of alice's INBOX, n times, one after the other.
removals() { local i; for i in $(seq "$1"); do echo "-- maddyctl removes message 1 of alice's INBOX:"; ctl_remove alice 1; sleep 0.8; done; }
additions() { local i; for i in $(seq "$1"); do echo "-- maddyctl adds a message to alice's INBOX:"; ctl_add alice "$2-$i"; sleep 0.8; done; }
pipe_log() { grep -v '^\[debug\]' $M/maddy.log | grep -i "updates pipe" | tail -1 | cut -c1-240; }

section "A2.E1 maddyctl adds and removes messages while a client has the mailbox open"
echo "in the runtime directory: $(ls $M/run)"
watch alice 9
additions 4 added-by-hand
removals 2
watched brief
told

section "A2.E2 what removing does on disk"
echo "files in the messages folder: $(nfiles)"
box alice | sed -n 2p
box bob | sed -n '1,3p'
echo "-- maddyctl removes message 1 of alice's INBOX:"; ctl_remove alice 1
echo "files in the messages folder: $(nfiles)"
echo "-- maddyctl copies message 1 of alice's INBOX to a new mailbox Archive:"
$CTL imap-mboxes create --cfg-block local_mailboxes alice@staff.test Archive 2>&1 | cut -c1-220
$CTL imap-msgs copy --cfg-block local_mailboxes alice@staff.test INBOX 1 Archive 2>&1 | cut -c1-220
echo "files in the messages folder: $(nfiles)"; ls $M/state/messages | sed 's/^/   /'
echo "-- maddyctl removes the account bob (its INBOX holds the mail of the earlier tests):"
$CTL users remove --cfg-block local_authdb -y bob@staff.test 2>&1 | cut -c1-220
echo "files in the messages folder: $(nfiles)"; ls $M/state/messages | sed 's/^/   /'
echo "accounts: $($CTL users list --cfg-block local_authdb | tr '\n' ' ')"

section "A2.E3 mail for the removed account, and the account made again"
msend bob@staff.test after-removal
account bob
box bob
msend bob@staff.test after-new-account
box bob

section "A2.E4 maddy stopped (SIGTERM) and started"
mbox_stop TERM
echo "in the runtime directory while it is stopped: $(ls $M/run | tr '\n' ' ')"
mbox_start
echo "in the runtime directory: $(ls $M/run)"
echo "log lines about the updates pipe failing so far: $(pipe_errors)"
watch alice 9
additions 3 added-after-the-restart
removals 3
watched brief
told

section "A2.E5 maddy killed (SIGKILL) and started"
mbox_stop KILL
echo "in the runtime directory while it is dead: $(ls $M/run | tr '\n' ' ')"
mbox_start
echo "-- maddy's log at this start:"; pipe_log
watch alice 9
removals 1
additions 2 added-after-the-kill
echo "-- a message arrives by SMTP:"
msend alice@staff.test after-the-kill | tail -1
watched
told
echo "-- the same mailbox for a client that connects now:"
imapc alice@staff.test pw-alice msgs INBOX | sed -n '1,2p'

section "A2.E6 stopped and started again in that state, then with the socket file removed"
mbox_stop TERM
echo "in the runtime directory while it is stopped: $(ls $M/run | tr '\n' ' ')"
mbox_start
echo "log lines about the updates pipe failing so far: $(pipe_errors)"
mbox_stop TERM
rm -f $M/run/*.sock
echo "the socket file is removed by hand; in the runtime directory: $(ls $M/run | tr '\n' ' ')"
mbox_start
echo "log lines about the updates pipe failing so far: $(pipe_errors)"
watch alice 8
additions 2 added-after-the-repair
removals 3
watched brief
told

section "A2 done"
now
