"""Versioned extension of pilot_v2 with balanced controls, frozen plans and bounded retries."""
from expand import *
from repro import eval_tests
from plan20 import api,obj,flows
from edit_guard import syntax,apply,advice,better
from reward3 import components,score,DEFAULT
import tempfile,shutil,sys,time,random,traceback,fcntl,difflib,threading
from statistics import mean
D=V.parent/'v3'
SEEDS=[1709,2879,3559]
PILOT=[23067,30542,37301]
def split():
    rows=read(V/'accepted/tasks.json')
    seen={t['index'] for t in rows}
    norm=lambda t:' '.join(t['problem_statement'].lower().split())
    old=[t['row'] for t in read(V.parent/'data/pool.json')+read(V.parent/'data/multi.json')]
    import tasks
    old+=tasks.rows()
    known={norm(t) for t in old+rows}
    used={digest(t['patch'].encode()) for t in old+rows}
    for f in sorted((V/'pool').glob('*__*.json')):
        for t in read(f):
            c=V/'artifacts'/str(t['index'])/'confirmation.json'
            if t['index'] in seen or norm(t) in known or t['sha'] in used or not c.exists():continue
            q=read(c)
            if q['ok'] and q==read(c.with_name('check.json')):
                t['checked_tests']=q['tests']
                rows.append(t);known.add(norm(t));used.add(t['sha']);seen.add(t['index'])
    for t in rows:
        repo=t['repo'].split('__')[-1].split('.')[0]
        t['split']='valid' if repo in ('tomli','typeguard','radon','prettytable') else 'test' if repo in ('click','marshmallow','langdetect','astroid','pipdeptree') else 'train'
        t['prompt_group']=digest(norm(t).encode())
        if norm(t) in {norm(x) for x in old}:assert t['split']=='train'
    assert len({t['prompt_group'] for t in rows})==len({t['sha'] for t in rows})==len(rows)
    assert all(t['split']=='train' for t in rows if t['index'] in PILOT+[11623,12204,13004,19722,37308])
    dest=D/'tasks.json'
    if dest.exists():assert read(dest)==rows
    else:save(dest,rows)
    for s in ['train','valid','test']:
        z=[r for r in rows if r['split']==s]
        print(s,len(z),len(set(r['repo'] for r in z)))
def team(flow,i,**roles):
    a,b,c=flow.split('-')
    if a=='one':roles.pop('partner')
    if b=='tests':roles.pop('review')
    return dict(flow=flow,size=1+int(a=='split')+int(b!='tests')+int(c=='new'),proposal=i,**roles)
def fixed():
    return [team(f,i,lead='Developer: diagnose and repair all assigned defects.',partner='Parallel developer: repair supporting modules and preserve interfaces.',review='Reviewer: find residual defects and cross-file conflicts.',integrate='Reconcile edits and fix remaining defects across all files.') for i,f in enumerate(['one-tests-return','one-both-return','split-tests-return','split-both-new'])]
def plans(t,cap,rounds):
    d=D/f'plans-{cap}-{rounds}'/str(t['index']);d.mkdir(exist_ok=True,parents=True)
    if (d/'plans.json').exists():return read(d/'plans.json')
    options=fixed()
    choices=['-'.join(f) for f in flows()]
    for i in [4,5]:
        schema=obj(flow=dict(type='string',enum=choices),**{k:dict(type='string') for k in ['lead','partner','review','integrate']})
        msg=f'Choose best Python repair workflow before checkout with {cap} generated tokens, {rounds} revision rounds. one/split: one developer or two parallel developers on first and remaining files. tests/review/both: feedback type. return/new: lead or new integrator revises. Give specific short role and duty for each, max 16 words, no code. Choices: {choices}\n'+t['problem_statement'][:2200]
        if len(t['files'])==1:
            msg=msg.replace('first and remaining files','first and second half of the same file')
        for n in range(4):
            path=d/f'{i}-{n}.json'
            if not path.exists():save(path,dict(api('planner',msg,schema,t['index']*100+i*5+n,500,.65),prompt=msg,schema=schema,temp=.65))
            a=read(path)
            if a['finish']!='stop':continue
            try:
                p=json.loads(a['raw'])
                if p['flow'] in choices and all(0<len(x.strip())<=360 for x in p.values()):
                    options.append(team(i=i,**p));choices.remove(p['flow']);break
            except (TypeError,ValueError,KeyError,AttributeError):pass
        else:raise ValueError('planner failed')
    save(d/'plans.json',options)
    return options

def view(src,issue,limit=28500):
    # Deterministic lexical windows. No gold patch lines or test labels.
    terms=set(re.findall(r'[a-z_]\w{3,}',issue.lower()))
    chunks=[]
    for i,(name,lines) in enumerate(src.items()):
        for start in range(0,len(lines),16):
            block=''.join(f'{j+1}:{lines[j][:320]}\n' for j in range(start,min(start+16,len(lines))))
            hit=len(terms.intersection(re.findall(r'[a-z_]\w{3,}',block.lower())))
            chunks.append((i,start,block,hit))
    parts=[]
    lengths=[sum(len(c[2].encode()) for c in chunks if c[0]==i) for i in range(len(src))]
    shares=[min(n,limit//len(src)) for n in lengths]
    if limit!=28500:
        for i,n in enumerate(lengths):
            shares[i]+=min(n-shares[i],limit-sum(shares))
    for i,name in enumerate(src):
        parts.append(f'\n{i} {name}\n')
        left=shares[i]
        kept=[]
        for _,j,b,h in sorted([c for c in chunks if c[0]==i],key=lambda c:(-c[3],c[1])):
            if len(b.encode())<=left:
                kept.append((j,b));left-=len(b.encode())
        parts.extend(b for j,b in sorted(kept))
    return ''.join(parts)

def work(job,port):
    t,p,cap,rounds,seed,stage=job
    row=t
    version=('v3.0' if stage=='pilot' else 'v3.1')+f'-{stage}-{cap}-r{rounds}'
    d=D/version/t['split']/str(t['index'])/f"{p['proposal']}-{seed}"
    d.mkdir(exist_ok=True,parents=True)
    if (d/'metrics.json').exists():return read(d/'metrics.json')
    started=time.monotonic()
    frozen=dict(protocol=version,task=t['index'],requirement=t['problem_statement'],plan=p,seed=seed,cap=cap,rounds=rounds,model='Qwen3.8-27B-UD-Q4_K_M',planner='Qwen2.5-3B-Instruct-Q4_K_M',temperature=.35,split=t['split'],tests=t['checked_tests'])
    if (d/'frozen.json').exists():assert read(d/'frozen.json')==frozen
    else:save(d/'frozen.json',frozen)
    cached=sum(read(f)['end']-read(f)['start'] for f in d.glob('*.api'))
    numbered=lambda src:view(src,t['problem_statement'][:2200],28500 if stage=='pilot' else 22500)
    repo=ROOT/row['repo'].split('/')[-1]
    def init(dst):
        shutil.copytree(repo,dst,dirs_exist_ok=True)
        subprocess.run(['git','apply','--whitespace=nowarn','-'],cwd=dst,input=row['patch'].encode(),check=True)
    with tempfile.TemporaryDirectory(dir=V) as tmp:
        root=Path(tmp);init(root)
        orig={f:(root/f).read_text().splitlines() for f in row['files']}
    syntax(orig)
    assert (stage=='extra')==(len(orig)==1)
    save(d/'source.json',orig)
    issue=row['problem_statement'][:2200]
    def run(src,tag):
        with tempfile.TemporaryDirectory(dir=V) as tmp:
            root=Path(tmp);init(root)
            for n,v in src.items():(root/n).write_text('\n'.join(v)+'\n')
            got,log,rc=eval_tests(root,row['checked_tests'])
        # Candidate import errors or worker termination may prevent collection.
        # Confirm the unchanged fixture before using the existing missing-test path.
        if rc not in (0,1,2,99) or 'INTERNALERROR>' in log:
            save(d/(tag+'.failure'),dict(rc=rc,log=log))
            candidate_failure=rc==-9 or (rc==4 and 'ERROR ' in log and ' - ' in log)
            if not candidate_failure or 'INTERNALERROR>' in log or tag in ('baseline','replay','control'):
                raise RuntimeError('test infrastructure')
            control,_=run(orig,'control')
            ft=set(row['FAIL_TO_PASS'])
            if control!={k:('failed' if k in ft else 'passed') for k in row['checked_tests']}:
                raise RuntimeError('invalid test environment')
            got={}
        save(d/(tag+'.rc'),rc)
        (d/(tag+'.log')).write_text(log)
        save(d/(tag+'.tests'),got)
        fb='\n'.join(l for l in log.splitlines() if l.startswith(('E ','E  ','FAILED','ERROR')))[:900]
        if stage!='pilot':
            failed=list(dict.fromkeys(k.split('[')[0] for k,v in got.items() if v!='passed'))
            fb=('Failing tests: '+str(failed)[:420]+'\n'+fb if failed else fb)
        return got,fb
    def call(tag,msg,schema,limit,s):
        file=d/(tag+'.api')
        if file.exists():
            a=read(file)
            if a['prompt']!=msg:raise ValueError('resume prompt mismatch')
            return a
        a=api('qwen',msg,schema,seed+s,limit,.35,port=port)
        a.update(prompt=msg,schema=schema,port=port)
        a['limit']=limit
        save(file,a)
        return a
    def editor(tag,src,idx,role,budget,offset,context=''):
        integer={'type':'integer'}
        schema=obj(edits=dict(type='array',items=obj(file=dict(type='integer',enum=idx),start=integer,end=integer,lines=dict(type='array',items={'type':'string'}))))
        if stage!='pilot':
            context+='\nThere may be independent faults beyond the stated symptom. Resolve each failing test across assigned files. Do not change test infrastructure.'
        prompt=('Repair Python regressions. No unrelated changes. Inspect every assigned file.\n'+issue+'\nNumbered files:'+numbered(src)+'\nRole: '+role+'\n'+context+
          '\nReturn concise JSON edits with file index, start, end and lines. Replace 1-based inclusive original ranges in assigned files only. One exact indented line per string. No overlap. Use empty edits if correct. Minimize replacements. File index and valid line bounds: '+str({i:(1,len(list(src.values())[i])) for i in idx}))
        half=stage=='extra' and p['flow'].startswith('split') and tag in ('lead','partner')
        if half:
            length=len(next(iter(src.values())))
            lo,hi=(1,length//2) if tag=='lead' else (length//2+1,length)
            prompt+=f' Only change lines {lo} through {hi}.'
        remaining=budget
        for trial in range(2):
            a=call(tag+str(trial),prompt,schema,int(.65*budget) if trial==0 else remaining,offset+trial)
            remaining-=a['usage']['completion_tokens']
            try:
                changed=apply(src,a['raw'],idx,a['finish'])
                if half:
                    edits=json.loads(a['raw'])['edits']
                    if any(e['start']<lo or e['end']>hi for e in edits):raise ValueError('outside assigned half')
                    return edits
                return {list(src)[i]:list(changed.values())[i] for i in idx}
            except ValueError as err:
                save(d/(tag+str(trial)+'.reject'),str(err))
                prompt+='\nPrevious response rejected: '+str(err)[:140]+'. Use a smaller valid correction.'
                if remaining<80:break
        if half:return []
        return {list(src)[i]:list(src.values())[i] for i in idx}
    allfiles=list(range(len(orig)))
    initial,aux,who=p['flow'].split('-')
    if initial=='split':
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(editor,'lead',orig,[0],p['lead'],cap//4,0)
            b=pool.submit(editor,'partner',orig,allfiles[1:] or [0],p['partner'],cap//4,5)
            if stage=='extra':
                try:draft=apply(orig,json.dumps(dict(edits=a.result()+b.result())),[0])
                except ValueError as err:
                    save(d/'merge.reject',str(err));draft=orig
            else:draft={**a.result(),**b.result()}
    else:draft=editor('lead',orig,allfiles,p['lead'],cap//2,0)
    save(d/'draft.json',draft)
    info=''
    if aux!='tests':
        left=cap//8
        for n in range(2):
            a=call('review'+str(n),issue+numbered(draft)+'\n'+p['review']+'\nOnly list at most two fixes under 20 words each. No code.',obj(findings={'type':'array','items':{'type':'string'}}),int(left*.7) if not n else left,10+n)
            left-=a['usage']['completion_tokens']
            note=advice(a['raw'],a['finish'])
            if note is not None:
                info+='\nIndependent review: '+note;break
            save(d/('review'+str(n)+'.reject'),'incomplete review')
    got,fb=run(draft,'draft')
    if aux!='review':info+='\nPublic pytest feedback: '+fb
    duty=p['integrate']
    if who=='return':
        duty='Continue as '+p['lead']+'; '+duty
        info+='\nPrevious developer scope: '+str([0] if initial=='split' else allfiles)
    submitted=draft;expect=got
    remaining=cap//2-(cap//8 if aux!='tests' else 0)
    for j in range(rounds):
        tag=f'revise{j}_'
        candidate=editor(tag,submitted,allfiles,duty,remaining//rounds,20+j*5,info)
        save(d/(tag+'.json'),candidate)
        result,feedback=run(candidate,tag)
        if not better(expect,result):
            submitted,expect=candidate,result
            if aux!='review':info+='\nLatest public pytest: '+feedback
    if set(expect)!=set(row['checked_tests']):
        baseline,_=run(orig,'baseline')
        if set(baseline)!=set(row['checked_tests']):raise RuntimeError('bad baseline')
        submitted,expect=orig,baseline
    save(d/'submitted.json',submitted)
    patch=''.join(''.join(difflib.unified_diff([l+'\n' for l in orig[n]],[l+'\n' for l in submitted[n]],'a/'+n,'b/'+n)) for n in orig)
    (d/'solution.patch').write_text(patch)
    actual,_=run(submitted,'replay')
    if stage!='pilot' and (read(d/'replay.rc') not in (0,1) or any(v not in ('passed','failed') for v in actual.values())):raise RuntimeError('invalid test exit')
    if actual!=expect or set(actual)!=set(t['checked_tests']):raise RuntimeError('replay mismatch')
    good={n for n,v in actual.items() if v=='passed'}
    targets=set(t['FAIL_TO_PASS']);needed=set(t['checked_tests'])
    fixed=len(targets&good);reg=len(needed-targets-good)
    calls=[read(f) for f in d.glob('*.api')]
    gen=sum(a['usage']['completion_tokens'] for a in calls)
    inp=sum(a['usage']['prompt_tokens'] for a in calls)
    assert gen<=cap and gen+inp<=163840
    seconds=time.monotonic()-started+cached
    changed=bool(patch)
    if not changed and fixed:raise RuntimeError('unchanged baseline drift')
    x=components(fixed,len(targets),reg,len(needed-targets),inp+gen,seconds,True,changed)
    metrics=dict(task=t['index'],config=p['proposal'],protocol=version,repo=t['repo'],seed=seed,targets=len(targets),fixed=fixed,regress=reg,probes=len(needed-targets),generated=gen,prompt=inp,seconds=seconds,resumed=bool(cached),calls=len(calls),truncated=sum(a['finish']=='length' for a in calls),rejected=sum(not f.name.startswith('review') for f in d.glob('*.reject')),changed=changed,replayed=True,sha=digest(patch.encode()),components=x,reward=score(x),weights=DEFAULT,legacy=x[1]+.2*(0 if reg else x[0])-.1*x[3]-.05*x[4])
    save(d/'metrics.json',metrics)
    print(version,t['index'],p['proposal'],seed,fixed,len(targets),round(seconds,1),flush=True)
    return metrics

def batch(jobs):
    import queue
    q=queue.Queue()
    for job in jobs:q.put(job)
    results=[];failed=[]
    def runner(port):
        while True:
            if (D/'PAUSE').exists():return
            try:job=q.get_nowait()
            except queue.Empty:return
            for attempt in range(3):
                try:
                    r=work(job,port)
                    assert r['replayed'] and r['task']==job[0]['index'] and r['seed']==job[4] and r['config']==job[1]['proposal']
                    results.append(r);break
                except Exception:
                    traceback.print_exc()
                    time.sleep(2**attempt)
            else:failed.append((job[0]['index'],job[1]['proposal'],job[4]))
    with ThreadPoolExecutor(6) as e:list(e.map(runner,[18437,18439]*3))
    if failed or len(results)!=len(jobs):raise RuntimeError(('incomplete',failed))
    return results

def stats(z):
    return dict(n=len(z),F=mean(r['components'][0] for r in z),G=mean(r['components'][2] for r in z),S=mean(r['components'][1] for r in z),R=mean(r['reward'] for r in z),seconds=mean(r['seconds'] for r in z),tokens=mean(r['generated']+r['prompt'] for r in z),reject=mean(bool(r['rejected']) for r in z),truncate=mean(bool(r['truncated']) for r in z))
def calibrate():
    rows=[t for t in read(D/'tasks.json') if t['index'] in PILOT]
    jobs=[(t,fixed()[i],c,r,s,'pilot') for t in rows for i in [0,3] for c in [4000,6000] for r in [1,2] for s in SEEDS]
    assert len(jobs)==72
    random.Random(178).shuffle(jobs)
    results=batch(jobs)
    table={k:stats([r for r in results if r['protocol']==k]) for k in sorted(set(r['protocol'] for r in results))}
    save(D/'calibration.json',table)
    print(table,flush=True)
if __name__=='__main__':
    D.mkdir(exist_ok=True)
    lock=open(D/'lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if sys.argv[1]=='split':split()
    elif sys.argv[1]=='pilot':calibrate()
