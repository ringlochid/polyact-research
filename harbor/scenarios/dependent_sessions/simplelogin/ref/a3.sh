# A3: telling afterwards whether a message went out encrypted. Uses the messages and records A1 and A2 left.
. /tmp/src/ref/lib.sh
L=/tmp/lab/pgp
C=$L/customer
O="python $LAB/p_ops.py"

section "A3.E1 every forwarded message of the earlier tests as the mailbox got it: encrypted or not, signed by the service or not, and its DKIM signature"
python $LAB/p_read.py $L $C $L/service.pub > $L/read.txt
python $LAB/mailinfo.py $L /tmp/lab/dkim.key > $L/info.txt
python $LAB/p_table.py $L/read.txt $L/info.txt

section "A3.E2 the service's record of each of those forwards (email_log), every column that is not an id or a time"
$O rows 2>&1 | grep -E "^(columns|email_log)" | sort | uniq -c | sed -E 's/^ +([0-9]+) /\1 x  /'

section "A3.E3 what the handler's log has for an encrypted forward and for one that went out unencrypted"
echo "encrypted:"
grep -E "Encrypt message using mailbox|encrypt for " $L/handler.log | logline | sed -E 's/<Mailbox [0-9]+ /<Mailbox /; s/for [0-9A-F]{40}/for <fingerprint>/' | sort -u | head -4 | sed 's/^/   /'
echo "unencrypted:"
grep -E "Cannot encrypt" $L/handler.log | logline | sed -E 's/<Contact [0-9]+ ([^ ]+) [0-9]+>/<Contact \1>/; s/<Alias [0-9]+ /<Alias /; s/<Mailbox [0-9]+ /<Mailbox /; s/<User [0-9]+ /<User /; s/key [0-9A-F]{40} .*/key <fingerprint> .../' | cut -c1-190 | sort -u | head -6 | sed 's/^/   /'

section "A3.E4 what the service says about the mailboxes now"
$O show 2>&1 | grep -E "^box[1246]" | sed -E 's/\.\.\.[0-9A-F]{8}/<fingerprint>/; s/^/   /'
$O api 6 2>&1 | grep "^api" | sed 's/^/   /'
