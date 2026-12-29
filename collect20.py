"""Fault-tolerant sampler. One process per GPU, static interleaved assignment."""
from collection_data import *
from plan20 import api,obj
from concurrent.futures import ThreadPoolExecutor
import traceback,time,random,difflib,fcntl
from contextlib import contextmanager

def numbered(src):
    return ''.join('\n'+str(i)+' '+name+'\n'+'\n'.join(str(j)+':'+l for j,l in enumerate(lines,1)) for i,(name,lines) in enumerate(src.items()))
def checked(src,edits,scope):
    out={}
    for e in edits:
        if e['file'] not in scope:raise ValueError('outside scope')
    for i in scope:
        n=list(src)[i];lines=src[n].copy();prev=len(lines)+1
        for e in sorted((e for e in edits if e['file']==i),key=lambda e:-e['start']):
            x,y=e['start'],e['end']
            if not (1<=x<=y<prev and isinstance(e['lines'],list)):raise ValueError('range')
            lines[x-1:y]=[v for l in e['lines'] for v in (l.splitlines() or [''])]
            prev=x
        out[n]=lines
    return out
def evaluate(d,r,src,tag):
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp);setup(root,r)
        for name in files(r):(root/name).write_text('\n'.join(src[name])+'\n')
        try:got,log=run(root,r)
        except subprocess.TimeoutExpired:got,log={},'timeout'
        except RuntimeError as err:
            if 'INTERNALERROR' in str(err):raise
            got,log={},'candidate execution error: '+str(err)
    (d/(tag+'.log')).write_text(log)
    ok={k for k,v in got.items() if v=='passed'}
    ft=set(r['FAIL_TO_PASS']);pt=set(r['PASS_TO_PASS'])
    metric=dict(targets=len(ft),fixed=len(ft&ok),regress=len(pt-ok),pass_total=len(ok),collected=len(got),success=(ft|pt)<=ok,missing=len((ft|pt)-got.keys()))
    # Only public names and short excerpts, never target labels or injected diffs.
    fb='\nPublic pytest: '+str(len(ok))+' passed. '+','.join(t.split('::')[-1] for t,v in got.items() if v=='failed')[:550]
    if len(ok)<len(got) or not got:fb+='\n'+'\n'.join(l for l in log.splitlines() if l.startswith(('E ','E   ','FAILED','ERROR','timeout','candidate')))[:680]
    return metric,fb
def process(key,idx,rep,r,port,pool):
    d=ROOT/key/f'p{idx}-s{rep}'
    d.mkdir(exist_ok=True)
    if (d/'result.json').exists():return
    plan=read(ROOT/key/'plans.json')[idx]
    flow=plan['flow']
    init,support,final=flow.split('-')
    seed=[1709,2879,3559][rep]
    start=time.time()
    save(d/'frozen.json',dict(id=r['instance_id'],key=key,plan=plan,seed=seed,port=port))
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp);setup(root,r)
        orig=source(root,r)
    allfiles=list(range(len(orig)))
    common="""Repair the Python library below. Multiple independent regressions exist, including ones not mentioned. Preserve public APIs. Files are indexed 0,1,... with 1-based line numbers.\nIssue: """+r['problem_statement'][:1800]
    def ask(stage,msg,budget,scope=None):
        path=d/(stage+'.api')
        if path.exists():a=read(path)
        else:
            if scope is not None:
                integer=dict(type='integer')
                schema=obj(edits=dict(type='array',items=obj(file=dict(type='integer',enum=scope),start=integer,end=integer,lines=dict(type='array',items=dict(type='string')))))
                msg+='\nOnly edit file indexes '+str(scope)+'. JSON {"edits":[{"file":0,"start":3,"end":4,"lines":["    fixed line"]}]}. Replace inclusive original ranges. Exact indentation. Minimal non-overlapping edits. No explanation. Empty edits if correct.'
            else:schema=obj(findings=dict(type='array',items=dict(type='string')))
            a=api('qwen',msg,schema,seed+{'lead':0,'partner':1,'audit':2,'final':3}[stage],budget,0.45,port=port)
            a.update(prompt_sha=hashlib.sha256(msg.encode()).hexdigest(),budget=budget)
            save(path,a)
        return a['raw']
    def editor(stage,src,scope,role,limit,note=''):
        prompt=common+numbered(src)+'\nAssignment: '+role+note
        raw=ask(stage,prompt,limit,scope)
        try:return checked(src,json.loads(raw)['edits'],scope)
        except (KeyError,TypeError,ValueError,AttributeError) as e:
            save(d/(stage+'.reject'),str(e))
            return {list(src)[i]:src[list(src)[i]] for i in scope}
    if init=='split':
        jobs=[pool.submit(editor,stage,orig,scope,plan[stage],1000) for stage,scope in [('lead',[0]),('partner',allfiles[1:])]]
        draft={**jobs[0].result(),**jobs[1].result()}
    else:draft=editor('lead',orig,allfiles,plan['lead'],2000)
    save(d/'draft.json',draft)
    info=''
    if support!='tests':
        advice=ask('audit',common+numbered(draft)+'\nIndependently review this revision; give at most three concise actionable findings, no edits. '+plan['review'],500)
        info+='\nReview advice: '+advice[:1500]
    if support!='review':
        scores,feedback=evaluate(d,r,draft,'draft')
        save(d/'draft.score',scores)
        info+=feedback
    role=plan['integrate']
    if final=='return':
        role='Continue your own assignment: '+plan['lead']+'. '+role
        info+='\nYour earlier edits: '+read(d/'lead.api')['raw'][:900]
    else:role='Independent integrator. '+role
    result=editor('final',draft,allfiles,role,2000 if support=='tests' else 1500,info)
    save(d/'submitted.json',result)
    delta=''.join(''.join(difflib.unified_diff([l+'\n' for l in orig[n]],[l+'\n' for l in result[n]],'a/'+n,'b/'+n)) for n in orig)
    (d/'solution.patch').write_text(delta)
    m,_=evaluate(d,r,result,'submission')
    calls=[read(p) for p in d.glob('*.api')]
    g=sum(a['usage']['completion_tokens'] for a in calls)
    inp=sum(a['usage']['prompt_tokens'] for a in calls)
    assert g<=4000 and sum(a['budget'] for a in calls)==4000
    m.update(plan=idx,flow=flow,size=plan['size'],seed=seed,instance_id=r['instance_id'],generated=g,prompt=inp,seconds=round(time.time()-start,2),rejects=[f.stem for f in d.glob('*.reject')],truncated=sum(a['finish']=='length' for a in calls),sha=hashlib.sha256(delta.encode()).hexdigest())
    m['reward']=round(int(m['success'])+0.2*(0 if m['regress'] else m['fixed']/m['targets'])-0.1*min(1,(g+inp)/50000)-0.05*min(1,m['seconds']/300),6)
    save(d/'result.json',m)
    print(key,idx,rep,m['fixed'],m['success'],g,m['seconds'],flush=True)
def main():
    gpu=int(sys.argv[1])
    lock=open(ROOT/f'gpu{gpu}.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    table=rows()
    assert len(table)==20
    work=[]
    for k,r in table.items():
        assert read(ROOT/k/'validated.json')['ok']
        assert len(set(p['flow'] for p in read(ROOT/k/'plans.json')))==6
        work.extend((k,i,s) for i in range(6) for s in range(3))
    # Shuffle task blocks; keep within-task prefixes reusable.
    order=list(table);random.Random(777).shuffle(order)
    order.sort(key=lambda k:0 if k=='988' else (1 if k=='1066' else 2))
    work.sort(key=lambda v:order.index(v[0]))
    def execute(t):
        k,i,s=t
        d=ROOT/k/f'p{i}-s{s}'
        for trial in range(3):
            try:
                process(k,i,s,table[k],18437 if gpu==1 else 18439,sub)
                return
            except Exception:
                print('retry',k,i,s,traceback.format_exc()[-600:],flush=True)
                time.sleep(5*(1+trial))
        (d/'ERROR').write_text('retries exhausted')
    with ThreadPoolExecutor(16) as sub,ThreadPoolExecutor(7) as ex:
        list(ex.map(execute,[t for t in work if order.index(t[0])%2==1-gpu]))
if __name__=='__main__':main()
