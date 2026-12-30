"""Run after the locked pilot. Plans and seeds are fixed before execution."""
from collect3 import *
import urllib.request

def choose(table):
    assert len(table)==4 and all(x['n']==18 for x in table.values())
    good={k:x for k,x in table.items() if x['truncate']<=.25 and x['reject']<=.4}
    if not good:raise ValueError('no protocol passed calibration')
    best=max(x['R'] for x in good.values())
    # Avoid paying for another round or larger cap on a tiny difference.
    key=min(k for k,x in good.items() if x['R']>=best-.02)
    return int(key.split('-')[-2]),int(key[-1])

def check(job,r):
    t,p,c,n,s,stage=job
    d=D/r['protocol']/t['split']/str(t['index'])/f"{p['proposal']}-{s}"
    frozen=read(d/'frozen.json')
    assert frozen['plan']==p and frozen['seed']==s and frozen['cap']==c and frozen['rounds']==n
    actual=read(d/'replay.tests')
    assert set(actual)==set(t['checked_tests'])
    good={k for k,v in actual.items() if v=='passed'}
    ft=set(t['FAIL_TO_PASS']);pt=set(actual)-ft
    assert len(ft&good)==r['fixed'] and len(pt-good)==r['regress']
    assert digest((d/'solution.patch').read_bytes())==r['sha']
    calls=[read(f) for f in d.glob('*.api')]
    assert sum(a['usage']['completion_tokens'] for a in calls)==r['generated']<=c
    assert sum(a['usage']['prompt_tokens'] for a in calls)==r['prompt']
    assert len(calls)<=10 and all(a['usage']['completion_tokens']<=a['limit'] for a in calls)
    assert list(r['components'])==list(components(r['fixed'],len(ft),r['regress'],len(pt),r['generated']+r['prompt'],r['seconds'],True,r['changed']))
    assert abs(score(r['components'])-r['reward'])<1e-9

def health():
    for port in (18437,18438,18439):
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:%d/health'%port,timeout=10) as a:
            assert json.load(a)['status']=='ok'
    if shutil.disk_usage(D).free<20*1024**3:raise RuntimeError('disk space low')

def run():
    health()
    cap,rounds=choose(read(D/'calibration.json'))
    rows=read(D/'tasks.json');extra=read(D/'extra.json')
    assert len(set(t['prompt_group'] for t in rows+extra))==len(set(t['sha'] for t in rows+extra))==len(rows+extra)
    assert len({(t['repo'],t['split']) for t in rows+extra})==len(set(t['repo'] for t in rows+extra))
    settings=dict(cap=cap,rounds=rounds,protocol='v3.1',tasks=len(rows+extra),seeds=SEEDS,
                  manifest=digest((D/'tasks.json').read_bytes()+(D/'extra.json').read_bytes()))
    if (D/'settings.json').exists():assert settings==read(D/'settings.json')
    else:save(D/'settings.json',settings)
    print(settings,flush=True)
    rng=random.Random(4281)
    pending=[]
    for split_name in ['train','valid','test']:
        primary=[r for r in rows if r['split']==split_name]
        other=[r for r in extra if r['split']==split_name]
        rng.shuffle(primary);rng.shuffle(other)
        # First batch covers two repositories, including an unseen training task.
        if split_name=='train':
            primary.sort(key=lambda r:0 if r['index'] in [1707,12261] else 1)
        for i,r in enumerate(primary):
            pending.append((r,'main'))
            if i>=2 and i%3==2 and other:pending.append((other.pop(),'extra'))
        pending.extend((r,'extra') for r in other)
    pos=0
    while pos<len(pending):
        if (D/'PAUSE').exists():raise RuntimeError('paused')
        health()
        chunk=pending[pos:pos+(2 if pos==0 else 5)]
        jobs=[]
        for t,stage in chunk:
            options=plans(t,cap,rounds)
            assert len(options)==6 and options[0]['size']==1
            jobs.extend((t,p,cap,rounds,s,stage) for p in options for s in SEEDS)
        random.Random(440+pos).shuffle(jobs)
        results=batch(jobs)
        index={(r['task'],r['config'],r['seed']):r for r in results}
        assert len(index)==len(jobs)
        for job in jobs:check(job,index[job[0]['index'],job[1]['proposal'],job[4]])
        pos+=len(chunk)
        quality=stats(results)
        save(D/f'batch-{pos:03}.json',dict(tasks=[r['index'] for r,_ in chunk],quality=quality))
        print('verified',pos,quality['reject'],quality['truncate'],flush=True)
        if quality['truncate']>.3 or quality['reject']>.5:raise RuntimeError('quality gate')
    save(D/'complete.json',settings)
if __name__=='__main__':
    lock=open(D/'lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    run()
