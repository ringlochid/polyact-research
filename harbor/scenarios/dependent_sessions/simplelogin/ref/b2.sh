# B2: mail to and from an alias on the custom domain. Uses B1's stand-in DNS and domain, and from chain A the
# handler set-up, the stand-in next server and the key made for mailbox 1 (with the customer's keyring to read with).
. /tmp/src/ref/lib.sh
DNSDIR=/tmp/lab/dns
PGP=/tmp/lab/pgp
L=/tmp/lab/domainmail
pkill -f "dnsd.py 53" 2> /dev/null; pkill -f "sink.py 2528" 2> /dev/null; pkill -f "email_handler.py -p 20396" 2> /dev/null
rm -rf $L; mkdir -p $L
D=shop.example
O="python $LAB/b_ops.py"
python $LAB/dnsd.py 53 $DNSDIR > $DNSDIR/dns.out 2>&1 &
DNS=$!
rules() { python $LAB/b_rules.py $DNSDIR "$(cat $DNSDIR/token)" "$@"; }
flags() { $O "$@" 2>&1 | grep "^flags" | sed 's/^/   /'; }
rules; flags check $D
python $LAB/b2_ops.py alias info@$D 2>&1 | grep "^alias"
python $LAB/b2_ops.py pgp $PGP/keys/1.asc 2>&1 | grep "^pgp"
sink 2528 $L
handler 20396 $L/handler.log POSTFIX_PORT=2528
show() { python $LAB/mailinfo.py $L /tmp/lab/dkim.key $1 | sed -E 's/^([0-9]+\.eml) from=<sl\.[a-z0-9.]+@([a-z.]+)> SIZE=[0-9]+ /\1 envelope-from=<bounce address>@\2 /; s/message-id=[^ ]* //; s/email-log-id=[^ ]* //; s/_[a-z]{5,12}@sl\.local/_<random>@sl.local/; s/"\\n </" </; s/ bytes=[0-9]+//' | sed 's/^/   /'; }
from() { echo $(( $(count_mail $L) + 1 )); }

section "B2.E1 a message to the alias on the customer's domain, as it reaches the mailbox (which has the PGP key of A1)"
send 20396 buyer@example.org info@$D "to the domain alias" | told
show 1
python $LAB/p_read.py $L $PGP/customer $PGP/service.pub 1 | sed 's/^/   /'
R=$(python $LAB/b2_ops.py reverse info@$D buyer@example.org 2>&1 | grep "^reverse" | sed 's/reverse //')
reply() { m=$(from); send 20396 domains@mailbox-one.test "$R" "$1" | told; show $m; }

section "B2.E2 the owner's reply through the alias, while every check of the domain stands"
reply "reply, all verified"

section "B2.E3 the DKIM check is run once while the DNS answers with an error; then a reply, with the DNS well again"
rules trouble=servfail; flags check $D dkim; rules
reply "reply after the failed DKIM check"
m=$(from); send 20396 buyer@example.org info@$D "to the domain alias, later" | told; show $m

section "B2.E4 the DKIM check is run again with the DNS well; then a reply"
flags check $D dkim
reply "reply after the good DKIM check"

section "B2.E5 the SPF and DMARC checks are run while the DNS answers with an error; then a reply"
rules trouble=servfail; flags check $D spf dmarc; rules
reply "reply after the failed SPF and DMARC checks"
flags check $D spf dmarc
kill $HANDLER $SINK $DNS 2> /dev/null
