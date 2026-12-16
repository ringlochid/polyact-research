#!/bin/bash
# Reference for A3: two settings of the sql block changed with mail already stored: compression, and the folder of
# the message files (fsstore). Each change is made the way the question says: stop maddy, edit the configuration,
# start it. Goes on with the instance and the mail A1 and A2 left. About 45 seconds, of which about 25 are waits
# for maddy to start and for the watching client.
. "$(dirname "$0")/mbox.sh"
exec > >(tee "$EVIDENCE/a3.txt") 2>&1
mbox_alive || { echo "the instance of A1 is not running"; exit 1; }
uids() { imapc alice@staff.test pw-alice msgs INBOX | sed -n 's/^uid \([0-9]*\) .*/\1/p'; }
# open_it <uid>: what a client gets when it opens the message.
open_it() { imapc alice@staff.test pw-alice raw INBOX "$1" | tail -1 | cut -c1-200; }
reconfigure() { mbox_stop TERM; mbox_conf "$1"; echo "the sql block is now:"; sed -n '/^sql/,/^}/p' $M/maddy.conf; mbox_start; }

section "A3.E0 the mail stored so far"
box alice | sed -n '1,3p'
OLD=$(uids | head -1)
echo "files in the messages folder: $(nfiles)"
echo "a file stored before any change starts with: $(starts "$M/state/messages/$(ls -tr $M/state/messages | head -1)")"

section "A3.E1 compression zstd is turned on"
reconfigure "    compression zstd"
echo "-- an old message (uid $OLD) opened by a client: $(open_it "$OLD")"
msend alice@staff.test stored-compressed | tail -1
ZSTD=$(uids | tail -1)
echo "-- the new message (uid $ZSTD) opened by a client: $(open_it "$ZSTD")"
echo "the newest file starts with: $(starts "$M/state/messages/$(ls -t $M/state/messages | head -1)")"
echo "the oldest file starts with: $(starts "$M/state/messages/$(ls -tr $M/state/messages | head -1)")"

section "A3.E2 compression is turned off again"
reconfigure ""
echo "-- the message stored compressed (uid $ZSTD) opened by a client: $(open_it "$ZSTD")"
msend alice@staff.test stored-plain-again | tail -1
echo "the newest file starts with: $(starts "$M/state/messages/$(ls -t $M/state/messages | head -1)")"

section "A3.E3 fsstore points to another folder; nothing is copied"
reconfigure "    fsstore $M/bigdisk"
echo "-- the mailbox listed by a client:"
box alice | sed -n '1,3p'
echo "-- an old message (uid $OLD) opened by a client: $(open_it "$OLD")"
msend alice@staff.test stored-in-the-new-folder | tail -1
MOVED=$(uids | tail -1)
echo "-- the new message (uid $MOVED) opened by a client: $(open_it "$MOVED")"
echo "files in the old folder: $(nfiles); files in the new folder: $(nfiles $M/bigdisk)"

section "A3.E4 the administration steps of the previous question with the folder moved"
watch alice 4
echo "-- maddyctl removes message 1 of alice's INBOX (stored before the change):"
$CTL imap-msgs remove --cfg-block local_mailboxes -y alice@staff.test INBOX 1 2>&1 | cut -c1-220
echo "exit status of maddyctl: ${PIPESTATUS[0]}"
watched brief
box alice | sed -n '1,2p'
echo "files in the old folder: $(nfiles); files in the new folder: $(nfiles $M/bigdisk)"
echo "-- maddyctl removes the account bob (its mail was stored before the change):"
$CTL users remove --cfg-block local_authdb -y bob@staff.test 2>&1 | cut -c1-220
echo "accounts: $($CTL users list --cfg-block local_authdb | tr '\n' ' ')"
echo "files in the old folder: $(nfiles); files in the new folder: $(nfiles $M/bigdisk)"

section "A3.E5 the change is taken back"
reconfigure ""
echo "-- an old message (uid $(uids | head -1)) opened by a client: $(open_it "$(uids | head -1)")"
echo "-- the message stored while the folder was moved (uid $MOVED) opened by a client: $(open_it "$MOVED")"
echo "-- the files of the other folder are copied into the folder in use:"
cp -n $M/bigdisk/* $M/state/messages/
echo "-- the same message opened by a client: $(open_it "$MOVED")"

section "A3 done"
now
