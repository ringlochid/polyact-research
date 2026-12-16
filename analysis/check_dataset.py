"""Cross-check 11 benchmark conditions with the reported solves."""
import re,csv,sys
from pathlib import Path
from collections import defaultdict
d=Path(sys.argv[1]) if len(sys.argv)>1 else Path('../polyact-run-metrics')
def read(path):
    with (d/path).open(encoding='utf8',newline='') as f:
        return [r for r in csv.DictReader(f) if r['counts_in_report']=='yes' and r['split']=='evaluation']
rows=read('index.csv')
targets=[
    (r'sol-qna\d-@-tog-r1',66,(34,13,29)),
    (r'luna-pro[1-6]-n5-\d-@-tog-r1',240,(207,119,121)),
    (r'luna-pro[1-6]-n10-\d-@-tog-r1',240,(206,78,89)),
    (r'sol-qna\d-@-tog-w272',66,(35,33)),
    (r'sol-qna\d-@-sep-r1',66,(39,39,35)),
    (r'luna-pro[1-6]-n20-\d-@-sep-r1',240,(206,192,181)),
    (r'luna-pro[1-6]-n40-\d-@-sep-r1',240,(206,196,200)),
    (r'sol-qna-@-r1.*',66,(41,35)),
    (r'luna-qna-@-r1.*',75,(21,15)),
    (r'luna-pro[1-6]-single-@-r1.*',240,(215,188))
]
def check():
    for pattern,count,expected in targets:
        tasks=[]
        scores=[]
        for structure in ('p','s','ssub')[:len(expected)]:
            rx=re.compile('e-'+pattern.replace('@',structure))
            arm=[r for r in rows if rx.fullmatch(r['job'])]
            tasks.append({r['task'] for r in arm})
            if len(arm)!=len(tasks[-1]):raise ValueError(f'Duplicates in {pattern} {structure}')
            scores.append(sum(int(r['solved'] or 0) for r in arm))
        print(pattern, [len(t) for t in tasks], scores)
        if any(t!=tasks[0] or len(t)!=count for t in tasks) or tuple(scores)!=expected:raise ValueError(pattern)
    total=defaultdict(int)
    solved=defaultdict(int)
    for row in read('science.csv'):
        key=row['structure']
        total[key]+=int(row['tasks'])
        solved[key]+=int(row['tasks'])*int(row['solved'] or 0)
    print('Science',dict(total),dict(solved))
    if set(total.values())!={59} or solved!={'PolyAct':18,'single agent':21,'single agent with a subagent tool':23}:raise ValueError('Science')

def revised_ratios():
    import gzip
    price={"gpt-6-luna":(10,1,50),"gpt-6.1-sol":(200,10,1000)}
    models={r["process"]:r["model"] for r in rows}
    cost=defaultdict(int)
    wall=defaultdict(int)
    with gzip.open(d/"calls.csv.gz","rt",encoding="utf8") as f:
        for r in csv.DictReader(f):
            p=r["process"]
            if p not in models:continue
            a,b,c=price[models[p]]
            cached=int(r["cache_read"] or 0)
            cost[p]+=(int(r["prompt"])-cached)*a+cached*b+int(r["output"])*c
            wall[p]=max(wall[p],int(r["offset_ms"])+int(r["duration_ms"] or 0))
    # Divide over the original group before applying any task exclusion.
    from collections import Counter
    with (d/"index.csv").open(encoding="utf8",newline="") as f:
        sizes=Counter(r["process"] for r in csv.DictReader(f))
    ratios=[(2.65,0.54),(3.73,1.77),(6.57,2.38),(3.13,0.55),(0.53,0.15),
            (1.87,0.36),(2.07,0.21),(1.63,1.31),(2.52,2.56),(2.89,2.10)]
    for (pattern,_,_),expected in zip(targets,ratios,strict=True):
        totals=[]
        for arm in ("p","s"):
            rx=re.compile("e-"+pattern.replace("@",arm))
            included=Counter(r["process"] for r in rows if rx.fullmatch(r["job"]))
            if not all(p in wall and p in cost for p in included):
                raise ValueError(f"Missing calls for {pattern} {arm}")
            totals.append([sum(m[p]*n/sizes[p] for p,n in included.items()) for m in (cost,wall)])
        result=tuple(round(a/b,2) for a,b in zip(*totals))
        print("Allocated",pattern,result)
        if result!=expected:raise ValueError((pattern,expected,result))
    for pattern,arms,n,usd,seconds in [
        (r'e-sol-dep-.*-@-r1',('p','s','ssub'),7,[10.1626596,7.82965],None),
        (r'e-luna-pro[1-6]-n(20|40)-\d-@-sep-r1',('p','ssub'),18,[8.76766862,4.37275052],[25137.787,90277.757])
    ]:
        totals=[]
        elapsed=[]
        solved=[]
        for arm in arms:
            group=[r for r in rows if re.fullmatch(pattern.replace('@',arm),r["job"])]
            ids={r["process"] for r in group}
            if len(ids) != n: raise ValueError("Process count mismatch")
            totals.append(sum(cost[p] for p in ids)/1e8)
            elapsed.append(sum(wall[p] for p in ids)/1000)
            solved.append(sum(int(r['solved'] or 0) for r in group))
        print(pattern,solved,totals,elapsed,round(totals[0]/totals[1],2),round(elapsed[0]/elapsed[1],2))
        if totals[:2] != usd: raise ValueError("Cost totals differ")
        if seconds:
            if elapsed != seconds: raise ValueError("Elapsed totals differ")
        elif round(elapsed[0]/elapsed[1],2)!=0.67:
            raise ValueError("Dependent session time ratio differs")
        elif solved != [49,22,38]: raise ValueError("Dependent session scores differ")
if __name__ == '__main__':
    check()
    revised_ratios()

