# The whole chain of reference scripts, in the order of the session's questions.
rm -rf /tmp/lab/evidence
bash /tmp/src/ref/run_chain.sh a1 a2 a3 b1 b2 c1 c2 c3 i1
cat /tmp/lab/evidence/times.txt
