# B1: what the custom-domain checks accept from the DNS, and what DNS trouble does to a verified domain.
. /tmp/src/ref/lib.sh
L=/tmp/lab/dns
pkill -f "dnsd.py 53" 2> /dev/null
rm -rf $L; mkdir -p $L
D=shop.example
O="python $LAB/b_ops.py"
psql_test "delete from custom_domain where domain = '$D'" > /dev/null 2>&1
python $LAB/dnsd.py 53 $L > $L/dns.out 2>&1 &
DNS=$!
$O setup $D 2>&1 | grep -E "^(ownership|MX|SPF|DKIM|DMARC)" > $L/expected.txt
grep "^ownership" $L/expected.txt | sed 's/.*: //' > $L/token
rules() { python $LAB/b_rules.py $L "$(cat $L/token)" "$@"; }
check() { $O check $D "$@" 2>&1 | grep -E "^(ownership|mx|spf|dkim|dmarc|flags):" | sed -E 's/sl-verification=[a-z]+/sl-verification=<token>/; s/^/   /'; }

section "B1.E1 the records the DNS page asks for, served exactly so"
sed -E 's/sl-verification=[a-z]+/sl-verification=<token>/' $L/expected.txt
rules; check

section "B1.E2 a second MX beside ours"
echo "a second MX with a larger number:"; rules mx="10 mx1.sl.local.|20 backup.other.example."; check mx | head -1
echo "a second MX with a smaller number:"; rules mx="5 backup.other.example.|10 mx1.sl.local."; check mx | head -1
echo "a second MX with the same number, ours first in the answer:"; rules mx="10 mx1.sl.local.|10 backup.other.example."; check mx | head -1
echo "the same two records, the other one first in the answer:"; rules mx="10 backup.other.example.|10 mx1.sl.local."; check mx | head -1
echo "the same two records from a server that turns the order of an answer at every question; six checks in a row:"
rules mx="10 mx1.sl.local.|10 backup.other.example." rotate=1
for i in 1 2 3 4 5 6; do check mx | head -1 | cut -c1-80; done

section "B1.E3 our MX with the host name in capitals"
rules mx="10 MX1.SL.LOCAL."; check mx | head -1

section "B1.E4 TXT records"
echo "SPF with more includes and -all:"; rules spf="v=spf1 include:_spf.other.example include:sl.local -all"; check spf | head -1
echo "the same SPF record served as two strings (one record), cut between two words:"; rules spf2="v=spf1 include:_spf.other.example |include:sl.local -all"; check spf | head -1
echo "DMARC with the stricter p=reject:"; rules dmarc="v=DMARC1; p=reject; pct=100; adkim=s; aspf=s"; check dmarc | head -1
echo "DMARC with the same tags and no spaces:"; rules dmarc="v=DMARC1;p=quarantine;pct=100;adkim=s;aspf=s"; check dmarc | head -1

section "B1.E5 a check while the DNS has trouble, on a domain that was fully verified"
rules; check | tail -1
echo "every check run while the DNS server answers with an error (SERVFAIL):"; rules trouble=servfail; check
echo "the DNS is well again and nobody runs a check:"; rules; $O flags $D 2>&1 | grep "^flags" | sed 's/^/   /'
echo "the checks are run again:"; check | tail -1
echo "one MX check while the DNS server does not answer at all:"; rules trouble=silent
s=$(date +%s); check mx | head -1; t=$(( $(date +%s) - s ))
echo "   the check took $([ $t -ge 4 ] && [ $t -le 9 ] && echo 'between 4 and 9 seconds' || echo "$t seconds")"
rules

section "B1.E6 the nightly job (cron.py -j check_custom_domain) on this domain while its MX lookup fails, seven nights, and then a good night"
rules trouble=servfail
for night in 1 2 3 4 5 6 7; do echo "   night $night: $(NOT_SEND_EMAIL=1 $O nightly $D 2>&1 | grep -E '^(flags|mail)' | tr '\n' ' ')"; done
rules; echo "   a night with the DNS well: $(NOT_SEND_EMAIL=1 $O nightly $D 2>&1 | grep -E '^(flags|mail)' | tr '\n' ' ')"
kill $DNS 2> /dev/null
