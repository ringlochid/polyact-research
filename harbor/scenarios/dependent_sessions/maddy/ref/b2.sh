#!/bin/bash
# Reference for B2: the rewriting rules of B1 placed in front of the mailboxes of the A chain, inside the block for
# staff.test. Uses the rules file B1 left (/tmp/lab/rw/rules) and the mailbox instance with the accounts and mail
# of A1. About 20 seconds.
. "$(dirname "$0")/mbox.sh"
exec > >(tee "$EVIDENCE/b2.txt") 2>&1
mbox_alive || { echo "the instance of A1 is not running"; exit 1; }
[ -f $LAB/rw/rules ] || { echo "the rules of B1 are not there"; exit 1; }
count() { imapc "$1@staff.test" "pw-$1" msgs INBOX | sed -n 's/^messages: //p'; }
rcpt_log() { grep -v '^\[debug\]' $M/maddy.log | grep 'RCPT' | tail -"${1:-1}" | cut -c1-260; }

section "B2.E0 the rules inside the block for staff.test"
mbox_stop TERM
mbox_conf "" "        destination staff.test {
            modify {
$(sed 's/^/                /' $LAB/rw/rules)
            }
            deliver_to &local_mailboxes
        }"
sed -n '/^smtp/,/^}/p' $M/maddy.conf
mbox_start
echo "accounts: $($CTL users list --cfg-block local_authdb | tr '\n' ' ')"

section "B2.E1 a plus address, into the mailbox that the earlier tests filled"
echo "alice's INBOX before: $(count alice) messages; its last one:"; box alice | tail -1
msend alice+news@staff.test plus-tag
msend Alice+News@Staff.Test plus-tag-other-spelling | tail -1
echo "alice's INBOX after: $(count alice) messages; its last two:"; box alice | tail -2
msend alice+a+b@staff.test two-tags
rcpt_log

section "B2.E2 two recipients that the rules turn into one account"
echo "alice's INBOX before: $(count alice) messages; files in the messages folder: $(nfiles)"
msend alice@staff.test,alice+x@staff.test both-forms
echo "alice's INBOX after: $(count alice) messages; files in the messages folder: $(nfiles)"
box alice | tail -1

section "B2.E3 the rules for the old domain and for postmaster"
account anna
account postmaster
msend anna@old-staff.test old-domain
msend postmaster bare-postmaster
msend postmaster@staff.test postmaster-with-domain | tail -1
rcpt_log 3

section "B2.E4 an address that a rule turns into one without an account"
account jobs
msend jobs@staff.test for-jobs
rcpt_log
echo "jobs's INBOX: $(count jobs) messages"
account hr
msend jobs@staff.test for-jobs-again | tail -1
echo "jobs's INBOX: $(count jobs) messages; hr's INBOX: $(count hr) messages"
box hr

section "B2 done"
now
