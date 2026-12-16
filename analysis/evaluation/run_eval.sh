#!/bin/bash
# run_eval.sh: the evaluation's runs (the e- jobs) through the analysis scripts (docs/experiment_plan.md 3, 7, 9).
# Run from the repository root. POLYACT_JOBS is the folder of the jobs' records (default ../polyact-runs/jobs) and
# POLYACT_OUT the folder the outputs are written to (default analysis/evaluation/out). The .txt files beside this
# script are its outputs on our runs; the Science parts of those are in ../terminal_bench_science/.
# Only the jobs present are used, so a part that has not been fetched yet is simply missing from its lines.
# paired.py is called as `S -- P`: "right minus left" is P minus S and "right / left" is P over S.
export PYTHONIOENCODING=utf-8
J=${POLYACT_JOBS:-../polyact-runs/jobs}
O=${POLYACT_OUT:-analysis/evaluation/out}
if [[ ! -d "$J" || "$J$O" =~ [[:space:]] ]]; then
    echo "Use a directory of extracted jobs and output paths without whitespace." >&2
    exit 2
fi
mkdir -p "$O" || exit 2
V="python harbor/v1_report.py"
SS=harbor/splits/skip_sol.txt
SL=harbor/splits/skip_luna.txt
g() { for p in "$@"; do ls -d $J/$p 2> /dev/null; done; }
SOLQ_P=$(g "e-sol-qna-p-r1*")
SOLQ_S=$(g "e-sol-qna-s-r1*")
SOLQ_M=$(g "e-sol-qna-smask-r1*")
LUNQ_P=$(g "e-luna-qna-p-r1*")
LUNQ_S=$(g "e-luna-qna-s-r1*")
PRO_P=$(g "e-luna-pro[1-6]-single-p-r1*")
PRO_S=$(g "e-luna-pro[1-6]-single-s-r1*")
# Science: the reported pass is the second (r2, four quarters).
TBS_P=$(g "e-sol-tbs-p-r2-q*")
TBS_S=$(g "e-sol-tbs-s-r2-q*")
if [ -n "$TBS_S" ] && grep -q 'Science exclusions are restored' "$SS"; then
    echo "Prepare Science splits locally before analysing Science records." >&2
    exit 2
fi
TBS_X=$(g "e-sol-tbs-ssub-r1-c*") # S+sub ran on Science once; paired with the reported P as it is
qna() { g "e-sol-qna[0-9]-$1-$2-r1"; }
smask() { g "e-sol-qna[0-9]-s-$1-smask-r1"; }
rules() { g "e-sol-qna[0-9]-$1-$2-rules-r1"; }
w272() { g "e-sol-qna[0-9]-$1-tog-w272"; }
curve() { g "e-sol-qnacurve-n$2-[0-9]-$1-tog-r1"; }
pro() { case $2 in 5 | 10) g "e-luna-pro[1-6]-n$2-[0-9]-$1-tog-r1" ;; *) g "e-luna-pro[1-6]-n$2-[0-9]-$1-sep-r1" ;; esac; }
protog() { pro $1 5; pro $1 10; }
prosep() { pro $1 20; pro $1 40; }
pair() { local name=$1; shift; echo "##### $name"; python harbor/paired.py "$@" --ci 2>&1; }

# Standard A, single tasks, P against S; the QnA parts also by the share of rubric items (fine).
{
echo "##### Sol QnA single"
$V a --p $SOLQ_P --s $SOLQ_S --skip $SS --save $O/a-sol-qna.txt
echo "##### Sol QnA single, rubric share"
$V a --p $SOLQ_P --s $SOLQ_S --skip $SS --measure fine
echo "##### Luna QnA single"
$V a --p $LUNQ_P --s $LUNQ_S --skip $SL --save $O/a-luna-qna.txt
echo "##### Luna QnA single, rubric share"
$V a --p $LUNQ_P --s $LUNQ_S --skip $SL --measure fine
echo "##### Luna Pro single"
$V a --p $PRO_P --s $PRO_S --skip $SL --save $O/a-luna-pro.txt
if [ -n "$TBS_S" ]; then
	echo "##### Sol Science"
	$V a --p $TBS_P --s $TBS_S --skip $SS --save $O/a-sol-tbs.txt
fi
echo "##### Pooled"
$V pooled $(ls $O/a-*.txt)
} > $O/1-standard-a.txt 2>&1

# Sessions, P against S (v1_report a: sessions drawn whole), per delivery and size.
{
for d in tog sep; do
	echo "##### Sol QnA sessions $d: P - S"
	$V a --p $(qna p $d) --s $(qna s $d) --skip $SS
	echo "##### Sol QnA sessions $d: P - S, rubric share"
	$V a --p $(qna p $d) --s $(qna s $d) --skip $SS --measure fine
done
for n in 5 10 20 40; do
	echo "##### Luna Pro sessions N=$n: P - S"
	$V a --p $(pro p $n) --s $(pro s $n) --skip $SL
done
echo "##### Luna Pro sessions at once (N 5, 10): P - S"
$V a --p $(protog p) --s $(protog s) --skip $SL
echo "##### Luna Pro sessions one by one (N 20, 40): P - S"
$V a --p $(prosep p) --s $(prosep s) --skip $SL
for n in 6 12 24; do
	echo "##### Sol QnA curve N=$n: P - S"
	$V a --p $(curve p $n) --s $(curve s $n) --skip $SS
done
} > $O/2-sessions-a.txt 2>&1

# Costs, calls and time of sessions and controls (paired.py; S -- P: right minus left = P - S, right / left = P / S).
{
for d in tog sep; do pair "Sol QnA sessions $d: S -- P" $(qna s $d) -- $(qna p $d) --skip $SS; done
for n in 5 10 20 40; do pair "Luna Pro sessions N=$n: S -- P" $(pro s $n) -- $(pro p $n) --skip $SL; done
pair "Luna Pro sessions at once: S -- P" $(protog s) -- $(protog p) --skip $SL
pair "Luna Pro sessions one by one: S -- P" $(prosep s) -- $(prosep p) --skip $SL
for n in 6 12 24; do pair "Sol QnA curve N=$n: S -- P" $(curve s $n) -- $(curve p $n) --skip $SS; done
pair "Sol QnA single: S -- P" $SOLQ_S -- $SOLQ_P --skip $SS
pair "Luna QnA single: S -- P" $LUNQ_S -- $LUNQ_P --skip $SL
pair "Luna Pro single: S -- P" $PRO_S -- $PRO_P --skip $SL
[ -n "$TBS_S" ] && pair "Science: S -- P" $TBS_S -- $TBS_P --skip $SS
} > $O/3-costs.txt 2>&1

# Standard B: per task, session minus single, P's difference minus S's.
{
for d in tog sep; do
	echo "##### B Sol QnA $d"
	$V b --p-single $SOLQ_P --s-single $SOLQ_S --p-session $(qna p $d) --s-session $(qna s $d) --skip $SS
done
for n in 5 10 20 40; do
	echo "##### B Luna Pro N=$n"
	$V b --p-single $PRO_P --s-single $PRO_S --p-session $(pro p $n) --s-session $(pro s $n) --skip $SL
done
for n in 6 12 24; do
	echo "##### B Sol QnA curve N=$n"
	$V b --p-single $SOLQ_P --s-single $SOLQ_S --p-session $(curve p $n) --s-session $(curve s $n) --skip $SS
done
echo "##### B Sol QnA curve, the whole kitty session (qna1, at once)"
$V b --p-single $SOLQ_P --s-single $SOLQ_S --p-session $J/e-sol-qna1-p-tog-r1 --s-session $J/e-sol-qna1-s-tog-r1 --skip $SS
} > $O/4-standard-b.txt 2>&1

# Variants and our tests (experiment_plan.md 7, 3.3).
{
echo "##### S-mask, single: P - S-mask"
$V a --p $SOLQ_P --s $SOLQ_M --skip $SS
for d in tog sep; do
	echo "##### S-mask, sessions $d: P - S-mask"
	$V a --p $(qna p $d) --s $(smask $d) --skip $SS
	echo "##### S-mask, sessions $d: S - S-mask (reference)"
	$V a --p $(qna s $d) --s $(smask $d) --skip $SS
done
for d in tog sep; do
	echo "##### S+sub, Sol QnA sessions $d: P - S+sub"
	$V a --p $(qna p $d) --s $(qna ssub $d) --skip $SS
done
for n in 5 10 20 40; do
	echo "##### S+sub, Luna Pro N=$n: P - S+sub"
	$V a --p $(pro p $n) --s $(pro ssub $n) --skip $SL
done
echo "##### S+sub, Luna Pro at once: P - S+sub"
$V a --p $(protog p) --s $(protog ssub) --skip $SL
echo "##### S+sub, Luna Pro one by one: P - S+sub"
$V a --p $(prosep p) --s $(prosep ssub) --skip $SL
if [ -n "$TBS_X" ]; then
	echo "##### S+sub, Science: P - S+sub"
	$V a --p $TBS_P --s $TBS_X --skip $SS
fi
echo "##### 272k, Sol QnA at once: P - S"
$V a --p $(w272 p) --s $(w272 s) --skip $SS
echo "##### 272k beside 60k, the same sessions at 60k: P - S"
$V a --p $(qna p tog) --s $(qna s tog) --skip $SS
for d in tog sep; do
	echo "##### Side constraints $d: P - S"
	$V a --p $(rules p $d) --s $(rules s $d) --skip $SS
done
} > $O/5-variants.txt 2>&1

{
for d in tog sep; do pair "S-mask sessions $d: S-mask -- P" $(smask $d) -- $(qna p $d) --skip $SS; done
pair "S-mask single: S-mask -- P" $SOLQ_M -- $SOLQ_P --skip $SS
for d in tog sep; do pair "S+sub Sol QnA $d: S+sub -- P" $(qna ssub $d) -- $(qna p $d) --skip $SS; done
pair "S+sub Luna Pro at once: S+sub -- P" $(protog ssub) -- $(protog p) --skip $SL
pair "S+sub Luna Pro one by one: S+sub -- P" $(prosep ssub) -- $(prosep p) --skip $SL
[ -n "$TBS_X" ] && pair "S+sub Science: S+sub -- P" $TBS_X -- $TBS_P --skip $SS
pair "272k: S -- P" $(w272 s) -- $(w272 p) --skip $SS
for d in tog sep; do pair "Side constraints $d: S -- P" $(rules s $d) -- $(rules p $d) --skip $SS; done
} > $O/6-variant-costs.txt 2>&1

# Side constraints: the three rules per answer.
{
for d in tog sep; do
	for f in p s; do
		echo "##### rules $d $f"
		python harbor/check_constraints.py $(rules $f $d)
	done
done
} > $O/7-constraints.txt 2>&1

# Mechanisms and judgement (3.2), per part and form.
lst() { echo "$@" | tr ' \n' ',,'; }
{
python analysis/evaluation/mech.py \
	"Sol QnA single P=$(lst $SOLQ_P)" "Sol QnA single S=$(lst $SOLQ_S)" "Sol QnA single S-mask=$(lst $SOLQ_M)" \
	"Luna QnA single P=$(lst $LUNQ_P)" "Luna QnA single S=$(lst $LUNQ_S)" \
	"Luna Pro single P=$(lst $PRO_P)" "Luna Pro single S=$(lst $PRO_S)" \
	"Science P=$(lst $TBS_P)" "Science S=$(lst $TBS_S)" "Science S+sub=$(lst $TBS_X)" \
	"Sol QnA tog P=$(lst $(qna p tog))" "Sol QnA tog S=$(lst $(qna s tog))" "Sol QnA tog S+sub=$(lst $(qna ssub tog))" "Sol QnA tog S-mask=$(lst $(smask tog))" \
	"Sol QnA sep P=$(lst $(qna p sep))" "Sol QnA sep S=$(lst $(qna s sep))" "Sol QnA sep S+sub=$(lst $(qna ssub sep))" "Sol QnA sep S-mask=$(lst $(smask sep))" \
	"Sol QnA curve P=$(lst $(curve p 6) $(curve p 12) $(curve p 24))" "Sol QnA curve S=$(lst $(curve s 6) $(curve s 12) $(curve s 24))" \
	"272k P=$(lst $(w272 p))" "272k S=$(lst $(w272 s))" \
	"Rules tog P=$(lst $(rules p tog))" "Rules tog S=$(lst $(rules s tog))" "Rules sep P=$(lst $(rules p sep))" "Rules sep S=$(lst $(rules s sep))" \
	"Pro N5 P=$(lst $(pro p 5))" "Pro N5 S=$(lst $(pro s 5))" "Pro N5 S+sub=$(lst $(pro ssub 5))" \
	"Pro N10 P=$(lst $(pro p 10))" "Pro N10 S=$(lst $(pro s 10))" "Pro N10 S+sub=$(lst $(pro ssub 10))" \
	"Pro N20 P=$(lst $(pro p 20))" "Pro N20 S=$(lst $(pro s 20))" "Pro N20 S+sub=$(lst $(pro ssub 20))" \
	"Pro N40 P=$(lst $(pro p 40))" "Pro N40 S=$(lst $(pro s 40))" "Pro N40 S+sub=$(lst $(pro ssub 40))" \
	"Dep P=$(lst $(g 'e-sol-dep-*-p-r1'))" "Dep S=$(lst $(g 'e-sol-dep-*-s-r1'))" "Dep S+sub=$(lst $(g 'e-sol-dep-*-ssub-r1'))"
} > $O/8-mechanisms.txt 2>&1

# Results that do not count, in place (9.1), and the cost table.
ALL=$(g "e-*" | grep -v -- "-dep-")
$V voids --check $ALL > $O/9-voids.txt 2>&1
# The per-job report excludes Science. Only condition totals are distributed.
REPORT_JOBS=$(printf '%s\n' "$ALL" | grep -v -- '/e-sol-tbs-')
if [ -n "$REPORT_JOBS" ]; then
    python harbor/job_table.py $REPORT_JOBS > $O/10-job-table.txt 2>&1
else
    : > "$O/10-job-table.txt"
fi
echo done
