"""Read only training logs from verified V3.1 batches. No network or model calls."""
import collections as C,json,re,sys,time,os,random,statistics as st
from pathlib import Path
from itertools import groupby
D=Path(__file__).resolve().parents[1]/'v3'
OUT=D/'diag'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def group(rows,fn):
    g=C.defaultdict(list)
    for r in rows:g[fn(r)].append(r)
    return g
def avg(rows,key):return st.mean(float(x[key]) for x in rows)
def why(msg,trunc):
    if trunc:return 'length'
    if 'outside assigned half' in msg:return 'half'
    if 'outside assignment' in msg:return 'scope'
    if 'require 1 <=' in msg:return 'range'
    if 'overlapping ranges' in msg:return 'overlap'
    if 'indent' in msg:return 'indent'
    if re.search(r'\.py line \d+:',msg):return 'syntax'
    if msg.startswith(('Expecting','Invalid','Unterminated','Extra data','expected edits')):return 'json'
    if msg.startswith(('expected replacement','file outside')):return 'schema'
    return 'unknown'
def inspect(d):
    r=read(d/'metrics.json');f=read(d/'frozen.json');p=f['plan']
    assert f['cap']==4000 and f['rounds']==1 and r['replayed'] and f['split']=='train'
    split,aux,who=p['flow'].split('-')
    stages={'lead':1000 if split=='split' else 2000,'revise0_':2000 if aux=='tests' else 1500}
    if split=='split':stages['partner']=1000
    if aux!='tests':stages['review']=500
    calls=[];slots=[];seen=set();dup=0;issue=0
    for role,cap in stages.items():
        member='lead' if role=='revise0_' and who=='return' else role
        part=[]
        for path in sorted(d.glob(role+'*.api')):
            a=read(path);msg=a['prompt'];u=a['usage']
            reject=path.with_suffix('.reject')
            bad=reject.exists();tr=a['finish']=='length';edit=role!='review'
            cause=why(read(reject),tr) if bad and edit else ''
            n=u['completion_tokens']
            try:parsed=json.loads(a['raw'])
            except ValueError:parsed=None
            issue+=len(f['requirement'][:2200]) if f['requirement'][:2200] in msg else 0
            body=msg.split('Numbered files:',1)[-1].split('\nRole:',1)[0]
            file=''
            for l in body.splitlines():
                if re.match(r'^\d+ .+\.py$',l):file=l
                elif file and re.match(r'^\d+:',l):
                    if (file,l) in seen:dup+=len(l)
                    seen.add((file,l))
            part.append(dict(tr=tr,hit=n>=a['limit'],edit=edit,bad=edit and bad,reason=cause,
                broken=parsed is None,nonempty=bool(edit and not bad and parsed and parsed.get('edits')),
                inp=u['prompt_tokens'],out=n,limit=a['limit'],role=role,member=member))
        assert part
        calls.extend(part)
        spent=sum(x['out'] for x in part)
        assert spent<=cap
        slots.append(dict(role=role,member=member,cap=cap,out=spent,inp=sum(x['inp'] for x in part),
            util=spent/cap,exhaust=spent>=cap,tr=any(x['tr'] for x in part),bad=any(x['bad'] for x in part),
            recovered=any(x['tr'] for x in part) and part[-1]['nonempty'],calls=part))
    members=[]
    for name,ss in group(slots,lambda s:s['member']).items():
        cap=sum(s['cap'] for s in ss);spent=sum(s['out'] for s in ss)
        members.append(dict(member=name,cap=cap,out=spent,util=spent/cap,exhaust=spent>=cap,
            inp=sum(s['inp'] for s in ss),bad=any(s['bad'] for s in ss),tr=any(s['tr'] for s in ss)))
    assert len(members)==p['size'] and sum(m['cap'] for m in members)==4000
    assert sum(m['out'] for m in members)==r['generated'] and sum(m['inp'] for m in members)==r['prompt']
    tok=r['prompt']+r['generated']
    F,S,G=r['components'][:3]
    def imbalance(z):return max(s['util'] for s in z)>=.99 and min(s['util'] for s in z)<.5
    merge=(d/'merge.reject').exists()
    assert r['rejected']==sum(x['bad'] for x in calls)+merge
    return dict(task=r['task'],seed=r['seed'],arm=r['config'],size=p['size'],repo=r['repo'],flow=p['flow'],
        F=F,S=S,G=G,R=r['reward'],sec=r['seconds'],inp=r['prompt'],out=r['generated'],tok=tok,
        util=r['generated']/4000,tr=bool(r['truncated']),bad=bool(r['rejected']),merge=merge,hit=any(x['hit'] for x in calls),
        F10=F*10000/tok,R10=r['reward']*10000/tok,dup=dup,issue=max(0,issue-len(f['requirement'][:2200])),
        imbalance=imbalance(members),stageimb=imbalance(slots),slots=slots,members=members,calls=calls,
        changed=r['changed'],feedback=aux!='review',failure=bool(list(d.glob('*.failure'))),resumed=r['resumed'])
def mean_task(rows,k):
    return st.mean(avg(z,k) for z in group(rows,lambda r:r['task']).values())
def flat(rows,k):return [x for r in rows for x in r[k]]
def render(stage,rows):
    out=[];add=out.append
    add('## '+stage+' · '+str(len(rows)//18)+' tasks · '+str(len(set(r['repo'] for r in rows)))+' repos · '+str(len(rows))+' runs\n')
    def table(title,cols):
        add('\n### '+title+'\n');add('|'+cols.replace(' ','|')+'|');add('|'+'---|'*len(cols.split()))
    def line(*args):add('|'+'|'.join(f'{v:.5f}' if type(v)==float else str(v) for v in args)+'|')
    groups={'all':rows}
    for k in ['size','arm','flow']:
        for v,z in sorted(group(rows,lambda r:r[k]).items()):groups[k+str(v)]=z
    groups['fixed']= [r for r in rows if r['arm']<4]
    keys='F S R G sec inp out tok util tr hit bad F10 R10 dup issue imbalance stageimb'.split()
    table('Task macro','group tasks runs '+' '.join(keys))
    for name,z in groups.items():
        line(name,len(set(r['task'] for r in z)),len(z),*[mean_task(z,k) for k in keys])
    table('Paired vs arm0','group filter tasks pairs dF F95 dR R95 dS S95 dG dInput dTotal')
    base={(r['task'],r['seed']):r for r in rows if r['arm']==0}
    for name,z in groups.items():
        if name.startswith('flow') or name in ('all','size1','arm0','fixed'):continue
        for mode in ('all','clean','similar'):
            pairs=[]
            for r in z:
                a=base[r['task'],r['seed']]
                if mode=='clean' and any(b['tr'] or b['bad'] for b in [a,r]):continue
                if mode=='similar' and max(r['tok'],a['tok'])>1.2*min(r['tok'],a['tok']):continue
                pairs.append(dict(task=r['task'],seed=r['seed'],**{k:r[k]-a[k] for k in ('F','R','S','G','inp','tok')}))
            by=group(pairs,lambda r:(r['task'],r['seed']))
            diffs=[dict(task=t,**{k:avg(s,k) for k in ('F','R','S','G','inp','tok')}) for (t,_),s in by.items()]
            blocks=group(diffs,lambda r:r['task'])
            ans=[]
            for k in ('F','R','S','G','inp','tok'):
                vals=[avg(s,k) for s in blocks.values()]
                ans.append(st.mean(vals) if vals else 'NA')
                if k in ('F','R','S'):
                    if len(vals)<2:ans.append('NA');continue
                    rng=random.Random(311)
                    b=sorted(sum(rng.choices(vals,k=len(vals)))/len(vals) for _ in range(2000))
                    ans.append(f'{b[49]:.4f}..{b[1949]:.4f}')
            line(name,mode,len(blocks),len(by),*ans)
    table('Pooled denominators','group tasks taskBad runs runBad members memberBad edits editBad calls length hit merge failure resumed brokenLength')
    for name,z in groups.items():
        c=flat(z,'calls');m=flat(z,'members');e=[a for a in c if a['edit']]
        line(name,len(set(r['task'] for r in z)),len(set(r['task'] for r in z if r['bad'])),len(z),sum(r['bad'] for r in z),
            len(m),sum(x['bad'] for x in m),len(e),sum(x['bad'] for x in e),len(c),sum(x['tr'] for x in c),sum(x['hit'] for x in c),
            sum(x['merge'] for x in z),sum(x['failure'] for x in z),sum(x['resumed'] for x in z),sum(x['tr'] and x['broken'] for x in c))
    table('Rejection counts','group length half scope range overlap json indent syntax schema unknown')
    for name,z in groups.items():
        counts=C.Counter(x['reason'] for x in flat(z,'calls'))
        line(name,*[counts[k] for k in 'length half scope range overlap json indent syntax schema unknown'.split()])
    table('Members and stages','group unit role n cap inp out util exhaust tr bad calls length hit editReject retryNonempty')
    for name,z in groups.items():
        if name.startswith('flow'):continue
        for kind,key in [('members','member'),('slots','role')]:
            for role,s in group(flat(z,kind),lambda x:x[key]).items():
                c=flat(s,'calls') if kind=='slots' else [a for a in flat(z,'calls') if a['member']==role]
                line(name,kind,role,len(s),*[avg(s,k) for k in ('cap','inp','out','util','exhaust','tr','bad')],len(c),avg(c,'tr'),avg(c,'hit'),avg(c,'bad'),sum(x.get('recovered',0) for x in s) if kind=='slots' else '-')
    table('Observed outcomes','group condition tasks runs F G S R changed')
    for name,z in groups.items():
        if name.startswith('flow'):continue
        for key in ('tr','bad','feedback'):
            for value,s in group(z,lambda r:r[key]).items():
                line(name,key+str(int(value)),len(set(r['task'] for r in s)),len(s),*[mean_task(s,k) for k in ('F','G','S','R','changed')])
    return '\n'.join(out)
def update():
    batches=sorted(D.glob('batch-*.json'))
    tasks={i for p in batches for i in read(p)['tasks']}
    out=['# V3.1 training diagnostics\n','Verified campaign prefix '+str(len(tasks))+'. Training only. See DIAGNOSTICS.md for definitions.\n']
    cache=OUT/'cache';cache.mkdir(parents=True,exist_ok=True)
    for stage in ['main','extra']:
        rows=[]
        root=D/f'v3.1-{stage}-4000-r1'/'train'
        if not root.exists():continue
        for path in sorted(root.iterdir()):
            if int(path.name) not in tasks:continue
            file=cache/(stage+path.name+'.json')
            if not file.exists():
                z=[inspect(f.parent) for f in sorted(path.glob('*/metrics.json'))]
                assert {(r['arm'],r['seed']) for r in z}=={(a,s) for a in range(6) for s in (1709,2879,3559)} and len(z)==18
                file.with_suffix('.tmp').write_text(json.dumps(z))
                file.with_suffix('.tmp').replace(file)
            rows.extend(read(file))
        if rows:out.append(render(stage,rows))
    dest=OUT/'DIAG_STATS.md'
    dest.with_suffix('.tmp').write_text('\n\n'.join(out)+'\n',encoding='utf8')
    dest.with_suffix('.tmp').replace(dest)
    print(time.ctime(),len(tasks),flush=True)
    return len(batches)
if __name__=='__main__':
    import fcntl
    OUT.mkdir(exist_ok=True)
    lock=open(OUT/'watch.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    last=-1
    while True:
        if len(list(D.glob('batch-*.json')))!=last:last=update()
        if '--watch' not in sys.argv or (D/'complete.json').exists() or (OUT/'STOP').exists():break
        time.sleep(60)
