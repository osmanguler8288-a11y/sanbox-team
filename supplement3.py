"""Additional single-file fault families, isolated from the multi-file study."""
from expand import *
import sys
D=V.parent/'v3'
kinds=['combine_file','lm_rewrite','func_pm_ctrl_invert_if','func_pm_remove_assign']
def extract():
    import tasks
    rows=read(D/'tasks.json')
    split={t['repo']:t['split'] for t in rows}
    old=rows+tasks.rows()+[z['row'] for f in ['multi.json','pool.json'] for z in read(V.parent/'data'/f)]
    norm=lambda t:' '.join(t['problem_statement'].lower().split())
    seen={norm(t) for t in old}
    used={digest(t['patch'].encode()) for t in old}
    buckets=collections.defaultdict(list)
    for t in load(['.'+k+'__' for k in kinds]):
        if t['repo'] not in split or norm(t) in seen or not 2<=len(t['FAIL_TO_PASS'])<=32 or len(t['PASS_TO_PASS'])<3:continue
        k=next(k for k in kinds if '.'+k+'__' in t['instance_id'])
        group=buckets[k,t['repo']]
        if len(group)>=5 or not validate(t,1) or len(t['files'])!=1 or t['sha'] in used or not 1500<t['source_bytes']<26000:continue
        seen.add(norm(t));used.add(t['sha'])
        t.update(split=split[t['repo']],family=k,prompt_group=digest(norm(t).encode()))
        group.append(t)
    save(D/'extra_candidates.json',[t for i in range(5) for g in buckets.values() for t in g[i:i+1]])
def verify():
    import repro
    groups=collections.defaultdict(list)
    for t in read(D/'extra_candidates.json'):groups[t['family']].append(t)
    def select(g):
        result=[]
        for t in g:
            if len(result)>=8:break
            ok=True
            for i in range(2):
                # Separate cache roots, sequential across checks.
                repro.Q=D/f'check{i}'
                repro.Q.mkdir(exist_ok=True)
                if not repro.trial(t):ok=False;break
            if ok:
                a,b=[read(D/f'check{i}'/str(t['index'])/'check.json') for i in range(2)]
                if a==b:
                    t['checked_tests']=a['tests'];result.append(t)
        return result
    rows=[]
    for k in kinds:
        selected=select(groups[k]);print(k,len(groups[k]),len(selected),flush=True);rows.extend(selected)
    save(D/'extra.json',rows)
if __name__=='__main__':
    if sys.argv[1]=='extract':extract()
    else:verify()
