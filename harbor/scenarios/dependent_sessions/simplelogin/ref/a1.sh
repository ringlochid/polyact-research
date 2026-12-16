# A1: what a mailbox with a PGP key receives, and which keys the service takes.
. /tmp/src/ref/lib.sh
L=/tmp/lab/pgp
pkill -f "sink.py 2526" 2> /dev/null; pkill -f "email_handler.py -p 20391" 2> /dev/null
rm -rf $L; mkdir -p $L/keys
C=$L/customer; mkdir -m 700 $C
G="gpg --homedir $C --batch --pinentry-mode loopback --passphrase ''"
O="python $LAB/p_ops.py"
$O setup 2>&1 | grep "^user" > /dev/null
# The service's own public key, to check the signatures it makes.
T=$(mktemp -d); chmod 700 $T
gpg --homedir $T --batch --import /app/local_data/private-pgp.asc > /dev/null 2>&1
gpg --homedir $T --batch --armor --export > $L/service.pub 2> /dev/null
rm -rf $T
gen() { # gen <n> <real name> <expiry> [gpg options]: an RSA key with an RSA encryption subkey, no passphrase
	local n=$1 name=$2 expire=$3; shift 3
	printf '%s\n' "Key-Type: RSA" "Key-Length: 2048" "Subkey-Type: RSA" "Subkey-Length: 2048" "Name-Real: $name" \
		"Name-Email: box$n@mailbox-pgp.test" "Expire-Date: $expire" "%no-protection" "%commit" > $L/keys/$n.params
	gpg --homedir $C --batch "$@" --gen-key $L/keys/$n.params > /dev/null 2>&1
	$G --armor --export box$n@mailbox-pgp.test > $L/keys/$n.asc
}
kinds() { gpg --homedir $C --batch --list-keys "$1" 2> /dev/null | grep -E "^(pub|sub)" | sed -E 's/ [0-9]{4}-[0-9]{2}-[0-9]{2}//g; s/ +/ /g' | tr '\n' ';'; }

section "A1.E1 the customer's keys, made with the container's gpg, and what happens when each is saved for a mailbox"
gen 1 "Box One" 0
printf '%s\n' "Key-Type: EDDSA" "Key-Curve: ed25519" "Subkey-Type: ECDH" "Subkey-Curve: cv25519" "Name-Real: Box Two" \
	"Name-Email: box2@mailbox-pgp.test" "Expire-Date: 0" "%no-protection" "%commit" > $L/keys/2.params
gpg --homedir $C --batch --gen-key $L/keys/2.params > /dev/null 2>&1
$G --armor --export box2@mailbox-pgp.test > $L/keys/2.asc
printf '%s\n' "Key-Type: RSA" "Key-Length: 2048" "Key-Usage: sign" "Name-Real: Box Three" \
	"Name-Email: box3@mailbox-pgp.test" "Expire-Date: 0" "%no-protection" "%commit" > $L/keys/3.params
gpg --homedir $C --batch --gen-key $L/keys/3.params > /dev/null 2>&1
$G --armor --export box3@mailbox-pgp.test > $L/keys/3.asc
gen 5 "Box Five" 1y --faked-system-time 20200101T000000
gpg --version | head -1
for n in 1 2 3 5; do
	echo "mailbox $n: $(kinds box$n@mailbox-pgp.test)"
	echo "   $($O save $n $L/keys/$n.asc 2>&1 | grep '^save' | sed -E 's/\.\.\.[0-9A-F]{8}/<fingerprint>/')"
done

sink 2526 $L
handler 20391 $L/handler.log POSTFIX_PORT=2526
S="send 20391 buyer@example.org"

section "A1.E2 mail to the two mailboxes whose keys were taken, read with the customer's private keys"
$S pgp1@sl.local "Quarterly figures" | told
$S pgp2@sl.local "Quarterly figures" | told
python $LAB/p_read.py $L $C $L/service.pub

section "A1.E3 the message for mailbox 1 as it is on the wire: what is readable without the key"
python $LAB/p_wire.py $L/mail/001.eml

section "A1.E4 the same with the mailbox's generic subject set to 'Encrypted message' (the corrected requirement)"
$O subject 1 "Encrypted message" 2>&1 | grep "^subject"
n=$(( $(count_mail $L) + 1 ))
$S pgp1@sl.local "Quarterly figures" | told
python $LAB/p_wire.py $L/mail/$(printf '%03d' $n).eml
python $LAB/p_read.py $L $C $L/service.pub $n inside

section "A1.E5 how long the handler takes over a message: a mailbox without a key, and one with"
$S pgp8@sl.local "plain" | told
$S pgp1@sl.local "encrypted" | told
grep -E "takes [0-9.]+ seconds" $L/handler.log | tail -2 | sed -E 's/.*rcpt_tos (\[[^]]*\]), takes ([0-9]+)\.([0-9])[0-9]* seconds.*/   handler: \1 took \2.\3 s/' | sed -E 's/took 0\.[0-4] s/took under half a second/; s/took 1\.[0-4] s/took 1.0 to 1.5 s/'
kill $HANDLER $SINK 2> /dev/null
