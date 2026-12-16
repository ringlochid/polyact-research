#!/bin/bash
# Reference for A1: delivery into local mailboxes (the sql module on SQLite, read over IMAP). Creates the mailbox
# instance in /tmp/lab/mbox and leaves it running with two accounts and their mail for A2, A3 and B2. About 50
# seconds, most of it building maddyctl; sleeps of about 12 seconds.
. "$(dirname "$0")/mbox.sh"
exec > >(tee "$EVIDENCE/a1.txt") 2>&1
pkill -9 -f "maddy -config $M/" 2> /dev/null
rm -rf $M; mkdir -p $M
build_ctl

section "A1.E0 the instance and two accounts"
mbox_conf
sed -n '/^sql/,$p' $M/maddy.conf
mbox_start
account alice
account bob
echo "accounts: $($CTL users list --cfg-block local_authdb | tr '\n' ' ')"
echo "in the state directory: $(ls $M/state | tr '\n' ' ')"

section "A1.E1 which addresses are taken"
msend alice@staff.test first
msend ALICE@Staff.TEST other-spelling
msend nobody@staff.test no-account
msend alice@staff.test,nobody@staff.test one-of-two-missing
msend alice@elsewhere.test other-domain
box alice

section "A1.E2 several recipients: what is stored"
echo "files in the messages folder before: $(nfiles)"
msend alice@staff.test,bob@staff.test for-both
echo "files in the messages folder after a message for two accounts: $(nfiles)"
msend alice@staff.test,Alice@Staff.Test same-account-twice
echo "files in the messages folder after a message naming one account twice: $(nfiles)"
box alice
box bob
python3 - "$M/state/all.db" <<'EOF'
import sqlite3, sys
db = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True)
print("rows in the table of messages:", db.execute("select count(*) from msgs").fetchone()[0])
print("rows in the table of message files (file, account, references):")
for key, uid, refs in db.execute("select id, uid, refs from extKeys order by rowid"):
    print("   %s  account %d  references %d" % (key, uid, refs))
EOF

section "A1.E3 a stored message next to what was sent"
echo "-- sent: From, To, Subject, Message-ID and one line of text; stored (uid 1 of alice):"
imapc alice@staff.test pw-alice raw INBOX 1
echo
echo "-- the messages folder:"; ls -ltr $M/state/messages | awk 'NR > 1 { print "   " $5 " bytes  " $9 }'
echo "-- the oldest of these files starts with: $(starts "$M/state/messages/$(ls -tr $M/state/messages | head -1)")"

section "A1.E4 a client that is already connected"
watch alice 5
msend alice@staff.test while-connected
watched

section "A1 done"
now
