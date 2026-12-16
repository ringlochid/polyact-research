# I1: what the alias search matches.
. /tmp/src/ref/lib.sh
O="python $LAB/i_ops.py"

section "I1.E1 the aliases of the test account"
$O setup 2>&1 | grep "^alias" | grep -v simplelogin-newsletter

section "I1.E2 searches, each run through the query the dashboard and the API use"
$O search shops shop shopping run runner running invoice 2024 "market farmers" "farmers market" "farmers the market" booking travel "travel booking" organize organ statement card bank "bank one" bank_one bank-one "john doe" example.com 2>&1 | grep "^search"
