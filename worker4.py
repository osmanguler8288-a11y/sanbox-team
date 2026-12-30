"""Isolated B4.1 runner forked from collect3.work. Never writes V3 artifacts."""
from collect3 import *
from budget4 import Ledger,TOTAL,atomic

def execute(t,p,initial_budget,arm,seed,stage,d,port):
    row=t
    cap,rounds=TOTAL,1
    version='B4.1-'+stage
    d.mkdir(exist_ok=True,parents=True)

    started=time.monotonic()
    frozen=dict(arm=arm,allocation=initial_budget,protocol=version,task=t['index'],requirement=t['problem_statement'],plan=p,seed=seed,cap=cap,rounds=rounds,model='Qwen3.8-27B-UD-Q4_K_M',planner='Qwen2.5-3B-Instruct-Q4_K_M',temperature=.35,split=t['split'],tests=t['checked_tests'])
    if (d/'frozen.json').exists():assert read(d/'frozen.json')==frozen
    else:save(d/'frozen.json',frozen)
    if (d/'metrics.json').exists():return read(d/'metrics.json')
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
    ledger=Ledger(initial_budget,arm in ('B','D'),d)
    barrier=threading.Barrier(2,timeout=500)
    first_ok={}
    def call(tag,msg,schema,limit,s):
        file=d/(tag+'.api')
        stage_id=next(k for k in ('lead','partner','review') if tag.startswith(k)) if not tag.startswith('revise') else 'integration'
        if file.exists():
            a=read(file)
            if a['prompt']!=msg or a['seed']!=seed+s or a['schema']!=schema:raise ValueError('resume prompt mismatch')
            ledger.settle(tag,a['usage']['completion_tokens'],a['finish'])
            return a
        if tag in ledger.state['pending']:
            raise RuntimeError('Uncertain prior call, reservation retained. Quarantine run: '+tag)
        # Protect every unstarted stage. Released credits can expand a retry.
        retry=tag.endswith('1')
        if stage_id=='integration' and not retry and ledger.dynamic:
            limit=int(.65*(initial_budget['integration']+ledger.state['pool']))
        borrow=stage_id=='integration' or retry
        if retry and stage_id in ('lead','partner') and arm!='solo':
            borrow=first_ok['partner' if stage_id=='lead' else 'lead']
        amount=ledger.reserve(stage_id,tag,TOTAL if retry else limit,borrow)
        a=api('qwen',msg,schema,seed+s,amount,.35,port=port)
        if a['finish'] not in ('stop','length'):raise RuntimeError('untrusted finish')
        a.update(prompt=msg,schema=schema,port=port,limit=amount)
        atomic(file,a)
        ledger.settle(tag,a['usage']['completion_tokens'],a['finish'])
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
        stage_id='integration' if tag.startswith('revise') else tag
        parallel=stage_id in ('lead','partner') and arm!='solo'
        budget=initial_budget[stage_id]
        remaining=budget
        for trial in range(2):
            a=call(tag+str(trial),prompt,schema,int(.65*budget) if trial==0 else remaining,offset+trial)
            remaining-=a['usage']['completion_tokens']
            try:
                changed=apply(src,a['raw'],idx,a['finish'])
                if half:
                    edits=json.loads(a['raw'])['edits']
                    if any(e['start']<lo or e['end']>hi for e in edits):raise ValueError('outside assigned half')
                ledger.close(stage_id)
                if parallel and trial==0:
                    first_ok[tag]=True
                    barrier.wait()
                if half:return edits
                return {list(src)[i]:list(changed.values())[i] for i in idx}
            except ValueError as err:
                save(d/(tag+str(trial)+'.reject'),str(err))
                prompt+='\nPrevious response rejected: '+str(err)[:140]+'. Use a smaller valid correction.'
                if parallel and trial==0:
                    first_ok[tag]=False
                    barrier.wait()
                if remaining<80:break
        ledger.close(stage_id)
        if half:return []
        return {list(src)[i]:list(src.values())[i] for i in idx}
    allfiles=list(range(len(orig)))
    initial,aux,who=p['flow'].split('-')
    if initial=='split':
        with ThreadPoolExecutor(2) as pool:
            def guarded(*args):
                try:return editor(*args)
                except BaseException:
                    barrier.abort();raise
            a=pool.submit(guarded,'lead',orig,[0],p['lead'],cap//4,0)
            b=pool.submit(guarded,'partner',orig,allfiles[1:] or [0],p['partner'],cap//4,5)
            if stage=='extra':
                try:draft=apply(orig,json.dumps(dict(edits=a.result()+b.result())),[0])
                except ValueError as err:
                    save(d/'merge.reject',str(err));draft=orig
            else:draft={**a.result(),**b.result()}
    else:draft=editor('lead',orig,allfiles,p['lead'],cap//2,0)
    save(d/'draft.json',draft)
    info=''
    if aux!='tests':
        left=initial_budget['review']
        for n in range(2):
            a=call('review'+str(n),issue+numbered(draft)+'\n'+p['review']+'\nOnly list at most two fixes under 20 words each. No code.',obj(findings={'type':'array','items':{'type':'string'}}),int(left*.7) if not n else left,10+n)
            left-=a['usage']['completion_tokens']
            note=advice(a['raw'],a['finish'])
            if note is not None:
                info+='\nIndependent review: '+note;break
            save(d/('review'+str(n)+'.reject'),'incomplete review')
        ledger.close('review')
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
    summary=ledger.summary()
    if summary['spent']!=gen:raise RuntimeError('billing mismatch')
    last={a['stage']:a['finish'] for a in ledger.state['calls'].values()}
    metrics.update(arm=arm,budget=summary,terminal_truncation=any(v=='length' for v in last.values()))
    atomic(d/'metrics.json',metrics)
    print(version,t['index'],p['proposal'],seed,fixed,len(targets),round(seconds,1),flush=True)
    return metrics
