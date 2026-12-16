# A2: keys that stop being usable after they were saved. Uses A1's keyring, keys, mailboxes and stand-in.
. /tmp/src/ref/lib.sh
L=/tmp/lab/pgp
C=$L/customer
G="gpg --homedir $C --batch --pinentry-mode loopback --passphrase ''"
O="python $LAB/p_ops.py"
fpr() { gpg --homedir $C --batch --with-colons --list-keys "$1" 2> /dev/null | awk -F: '/^fpr/ {print $10; exit}'; }
kinds() { gpg --homedir $C --batch --list-keys "$1" 2> /dev/null | grep -E "^(pub|sub)" | sed -E 's/ [0-9]{4}-[0-9]{2}-[0-9]{2}//g; s/ +/ /g' | tr '\n' ';'; }
pkill -f "sink.py 2526" 2> /dev/null; pkill -f "email_handler.py -p 20391" 2> /dev/null; sleep 0.5
sink 2526 $L
handler 20391 $L/handler.log POSTFIX_PORT=2526
S="send 20391 buyer@example.org"
from() { echo $(( $(count_mail $L) + 1 )); }
read_from() { python $LAB/p_read.py $L $C $L/service.pub $1; }

section "A2.E1 two keys that will run out in under a minute: a whole key (mailbox 4), and only the encryption subkey of a key whose primary key has no expiry (mailbox 6)"
printf '%s\n' "Key-Type: RSA" "Key-Length: 2048" "Subkey-Type: RSA" "Subkey-Length: 2048" "Name-Real: Box Four" \
	"Name-Email: box4@mailbox-pgp.test" "Expire-Date: seconds=50" "%no-protection" "%commit" > $L/keys/4.params
gpg --homedir $C --batch --gen-key $L/keys/4.params > /dev/null 2>&1
printf '%s\n' "Key-Type: RSA" "Key-Length: 2048" "Key-Usage: cert,sign" "Subkey-Type: RSA" "Subkey-Length: 2048" "Subkey-Usage: encrypt" \
	"Name-Real: Box Six" "Name-Email: box6@mailbox-pgp.test" "Expire-Date: 0" "%no-protection" "%commit" > $L/keys/6.params
gpg --homedir $C --batch --gen-key $L/keys/6.params > /dev/null 2>&1
$G --quick-set-expire $(fpr box6@mailbox-pgp.test) seconds=50 '*' > /dev/null 2>&1
# A third key that lasts as long, saved for two mailboxes (9 and 10): for section E6.
printf '%s\n' "Key-Type: RSA" "Key-Length: 2048" "Subkey-Type: RSA" "Subkey-Length: 2048" "Name-Real: Box Nine" \
	"Name-Email: box9@mailbox-pgp.test" "Expire-Date: seconds=50" "%no-protection" "%commit" > $L/keys/9.params
gpg --homedir $C --batch --gen-key $L/keys/9.params > /dev/null 2>&1
MADE=$(date +%s)
for n in 4 6; do
	$G --armor --export box$n@mailbox-pgp.test > $L/keys/$n.asc
	echo "mailbox $n: $(kinds box$n@mailbox-pgp.test | sed -E 's/\[expires: [^]]*\]/[expires soon]/g')"
	echo "   $($O save $n $L/keys/$n.asc 2>&1 | grep '^save' | sed -E 's/\.\.\.[0-9A-F]{8}/<fingerprint>/')"
done
$G --armor --export box9@mailbox-pgp.test > $L/keys/9.asc
echo "mailboxes 9 and 10, one key for both: $(kinds box9@mailbox-pgp.test | sed -E 's/\[expires: [^]]*\]/[expires soon]/g')"
$O save 9,10 $L/keys/9.asc 2>&1 | grep '^save' | sed -E 's/\.\.\.[0-9A-F]{8}/<fingerprint>/; s/^/   /'
STORED4=$($O show 2>&1 | grep "^box4" | sed -E 's/.*key \.\.\.([0-9A-F]{8}).*/\1/')
m=$(from)
for n in 4 6; do $S pgp$n@sl.local "while the key is good" | told; done
read_from $m

section "A2.E2 mail after the keys have run out"
now=$(date +%s); [ $((now - MADE)) -lt 58 ] && sleep $((58 - (now - MADE)))
m=$(from); mark=$(wc -l < $L/handler.log)
for n in 4 6; do $S pgp$n@sl.local "after the key ran out" | told; done
read_from $m
echo "handler log:"
tail -n +$((mark + 1)) $L/handler.log | grep -E "Cannot encrypt message|Finish mail_from" | logline | sed -E 's/<Contact [0-9]+ ([^ ]+) [0-9]+>/<Contact \1>/; s/<Alias [0-9]+ /<Alias /; s/<Mailbox [0-9]+ /<Mailbox /; s/<User [0-9]+ /<User /; s/takes [0-9.]+ seconds/takes N seconds/' | cut -c1-200 | sed 's/^/   /'

section "A2.E3 the nightly check of the saved keys (cron.py -j sanity_check runs it), and the state afterwards"
m=$(from)
POSTFIX_PORT=2526 $O nightly 2>&1 | grep -E "PGP key invalid|send email to" | logline | sed -E 's/<Mailbox [0-9]+ /<Mailbox /' | sed 's/^/   /'
python $LAB/mailinfo.py $L /tmp/lab/dkim.key $m | sed -E 's/^([0-9]+\.eml) from=[^ ]+ (SIZE=[0-9]+ )?(rcpt=[^ ]+ subject=".*") header-from.*/   \1 \3/'
$O show 2>&1 | grep -E "^box[46]" | sed -E 's/\.\.\.[0-9A-F]{8}/<fingerprint>/; s/^/   /'
m=$(from)
$S pgp6@sl.local "the night after" | told
read_from $m

section "A2.E4 the owner of mailbox 4 extends the key at home: before and after saving it again"
F4=$(fpr box4@mailbox-pgp.test)
$G --quick-set-expire $F4 1y > /dev/null 2>&1; $G --quick-set-expire $F4 1y '*' > /dev/null 2>&1
echo "the key at home now: $(kinds box4@mailbox-pgp.test | sed -E 's/\[expires: [^]]*\]/[expires in a year]/g')"
m=$(from)
$S pgp4@sl.local "extended at home, not saved again" | told
$G --armor --export box4@mailbox-pgp.test > $L/keys/4b.asc
echo "   $($O save 4 $L/keys/4b.asc 2>&1 | grep '^save' | sed -E "s/\.\.\.$STORED4/the same fingerprint as before/; s/\.\.\.[0-9A-F]{8}/ANOTHER fingerprint/")"
$S pgp4@sl.local "extended and saved again" | told
read_from $m

section "A2.E5 the handler is restarted (it starts with an empty keyring of its own): mail to mailbox 1, whose key was saved in A1"
kill $HANDLER; sleep 0.5
handler 20391 $L/handler.log POSTFIX_PORT=2526
grep -o "WARNING: Use a temp directory for GNUPGHOME" $L/handler.log | head -1
m=$(from)
$S pgp1@sl.local "after the restart" | told
read_from $m
grep -E "\(re-\)load public key|retry to encrypt" $L/handler.log | logline | sed -E 's/<Mailbox [0-9]+ /<Mailbox /' | head -2 | sed 's/^/   /'

section "A2.E6 one key saved for two mailboxes (9 and 10); it has run out; the owner extends it at home and saves it again for mailbox 9 only"
quiet() { told | sed -E 's/: reply (at once|after [^:]*): /: /'; }   # the reply without how long it took
m=$(from)
$S pgp10@sl.local "mailbox 10, the key has run out" | quiet
F9=$(fpr box9@mailbox-pgp.test)
$G --quick-set-expire $F9 1y > /dev/null 2>&1; $G --quick-set-expire $F9 1y '*' > /dev/null 2>&1
$G --armor --export box9@mailbox-pgp.test > $L/keys/9b.asc
echo "   $($O save 9 $L/keys/9b.asc 2>&1 | grep '^save' | sed -E 's/\.\.\.[0-9A-F]{8}/<fingerprint>/')"
copy10() { $O same 10 $L/keys/9.asc 2>&1 | grep '^same' | sed -E 's/^same: /   /; s/this copy/still the copy that has run out/'; }
copy10
$S pgp10@sl.local "mailbox 10, before any mail for mailbox 9" | quiet
$S pgp9@sl.local "mailbox 9, the extended key saved for it" | quiet
$S pgp10@sl.local "mailbox 10 again, nothing saved for it" | quiet
echo "the handler is restarted"
kill $HANDLER; sleep 0.5
handler 20391 $L/handler.log POSTFIX_PORT=2526
$S pgp10@sl.local "mailbox 10, first mail after the restart" | quiet
$S pgp9@sl.local "mailbox 9, after the restart" | quiet
$S pgp10@sl.local "mailbox 10, after that" | quiet
copy10
read_from $m
kill $HANDLER $SINK 2> /dev/null
