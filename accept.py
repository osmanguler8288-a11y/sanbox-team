"""Run an independent second checkout before accepting the new task pool."""
from repro import *
from collections import defaultdict
def norm(t):return ' '.join(t['problem_statement'].lower().split())
def keep(t):
    d=Q/str(t['index']);c=d/'check.json'
    if not c.exists() or not read(c)['ok']:return False
    if not (d/'confirmation.json').exists():
        c.rename(d/'pass1.json')
        try:
            trial(t)
            c.rename(d/'confirmation.json')
        finally:
            (d/'pass1.json').rename(c)
    return read(d/'confirmation.json')['ok'] and read(c)==read(d/'confirmation.json')
def main():
    candidates=[t for f in sorted((V/'pool').glob('*__*.json')) for t in read(f)]
    old=[t['row'] for t in read(V.parent/'data/pool.json')]
    known={norm(t) for t in old}
    used={digest(t['patch'].encode()) for t in old}
    with ThreadPoolExecutor(8) as pool:
        ok=list(pool.map(keep,candidates))
    groups=defaultdict(list)
    for t,p in zip(candidates,ok):
        if not p or norm(t) in known or t['sha'] in used:continue
        known.add(norm(t));used.add(t['sha'])
        t['checked_tests']=read(Q/str(t['index'])/'confirmation.json')['tests']
        groups[t['repo']].append(t)
    selected=[]
    for i in range(100):
        for repo,g in sorted(groups.items()):
            if len(g)>i and len(selected)<200:selected.append(g[i])
    print('eligible',sum(map(len,groups.values())),'repos',len(groups),'selected',len(selected),flush=True)
    if len(selected)<200 or len(groups)<21:raise ValueError('insufficient independent samples')
    assert len(set(t['sha'] for t in selected))==len(set(norm(t) for t in selected))==200
    dest=V/'accepted';dest.mkdir(exist_ok=True)
    save(dest/'tasks.json',selected)
    import csv
    with (dest/'manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['index','instance','repo','files','targets','regression_probed','regression_available','clean_rounds','fault_rounds','sha256'])
        for t in selected:w.writerow([t['index'],t['instance_id'],t['repo'],len(t['files']),len(t['FAIL_TO_PASS']),len(t['checked_tests'])-len(t['FAIL_TO_PASS']),len(t['PASS_TO_PASS']),2,2,t['sha']])
    print('selected by repo',collections.Counter(t['repo'] for t in selected))
if __name__=='__main__':main()
