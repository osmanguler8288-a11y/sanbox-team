"""Small trial only. Known source-file scope, no gold lines or test labels in model inputs."""
from expand import *
from repro import eval_tests
from plan20 import api,obj
from edit_guard import syntax,apply,advice,better
from predict_v1 import rank
from collect20 import numbered
from concurrent.futures import ThreadPoolExecutor
import tempfile,shutil,sys,time
def plan(row):
    d=V/'pilot'/str(row['index'])
    opts=read(d/'plans.json')
    train=read(V/'predictor/model.json')
    candidates=[dict(requirement=row['problem_statement'],plan=p) for p in opts]
    scores=rank(train,candidates)
    best=int(scores.argmax())
    chosen=[0,best if best!=0 else int(scores.argsort()[-2])]
    save(d/'decision.json',dict(scores=scores.tolist(),best=best,chosen=chosen))
    return [(row,d,opts[i]) for i in chosen]

def work(job):
    row,folder,p=job
    d=folder/('cfg'+str(p['proposal']));d.mkdir(exist_ok=True)
    if (d/'metrics.json').exists():return
    save(d/'frozen.json',p)
    seed=1709
    repo=ROOT/row['repo'].split('/')[-1]
    def init(dst):
        shutil.copytree(repo,dst,dirs_exist_ok=True)
        subprocess.run(['git','apply','--whitespace=nowarn','-'],cwd=dst,input=row['patch'].encode(),check=True)
    with tempfile.TemporaryDirectory(dir=V) as tmp:
        root=Path(tmp);init(root)
        orig={f:(root/f).read_text().splitlines() for f in row['files']}
    syntax(orig)
    issue=row['problem_statement'][:2200]
    def run(src,tag):
        with tempfile.TemporaryDirectory(dir=V) as tmp:
            root=Path(tmp);init(root)
            for n,v in src.items():(root/n).write_text('\n'.join(v)+'\n')
            got,log,rc=eval_tests(root,row['checked_tests'])
        (d/(tag+'.log')).write_text(log)
        save(d/(tag+'.tests'),got)
        return got,'\n'.join(l for l in log.splitlines() if l.startswith(('E ','E  ','FAILED','ERROR')))[:900]
    def call(tag,msg,schema,limit,s):
        file=d/(tag+'.api')
        if file.exists():return read(file)
        a=api('qwen',msg,schema,seed+s,limit,.35)
        a['limit']=limit
        save(file,a)
        return a
    def editor(tag,src,idx,role,budget,offset,context=''):
        integer={'type':'integer'}
        schema=obj(edits=dict(type='array',items=obj(file=dict(type='integer',enum=idx),start=integer,end=integer,lines=dict(type='array',items={'type':'string'}))))
        prompt=('Repair Python regressions. No unrelated changes. Inspect every assigned file.\n'+issue+'\nNumbered files:'+numbered(src)+'\nRole: '+role+'\n'+context+
          '\nReturn concise JSON edits with file index, start, end and lines. Replace 1-based inclusive original ranges in assigned files only. One exact indented line per string. No overlap. Use empty edits if correct. Minimize replacements. File index and valid line bounds: '+str({i:(1,len(list(src.values())[i])) for i in idx}))
        remaining=budget
        for trial in range(2):
            a=call(tag+str(trial),prompt,schema,int(.65*budget) if trial==0 else remaining,offset+trial)
            remaining-=a['usage']['completion_tokens']
            try:
                changed=apply(src,a['raw'],idx,a['finish'])
                return {list(src)[i]:list(changed.values())[i] for i in idx}
            except ValueError as err:
                save(d/(tag+str(trial)+'.reject'),str(err))
                prompt+='\nPrevious response rejected: '+str(err)[:140]+'. Use a smaller valid correction.'
                if remaining<80:break
        return {list(src)[i]:list(src.values())[i] for i in idx}
    allfiles=list(range(len(orig)))
    initial,aux,who=p['flow'].split('-')
    if initial=='split':
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(editor,'lead',orig,[0],p['lead'],1000,0)
            b=pool.submit(editor,'partner',orig,allfiles[1:],p['partner'],1000,5)
            draft={**a.result(),**b.result()}
    else:draft=editor('lead',orig,allfiles,p['lead'],2000,0)
    save(d/'draft.json',draft)
    info=''
    if aux!='tests':
        left=500
        for n in range(2):
            a=call('review'+str(n),issue+numbered(draft)+'\n'+p['review']+'\nOnly list at most two fixes under 20 words each. No code.',obj(findings={'type':'array','items':{'type':'string'}}),310 if not n else left,10+n)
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
    final=editor('final',draft,allfiles,duty,2000 if aux=='tests' else 1500,20,info)
    result,_=run(final,'candidate')
    fallback=better(got,result)
    submitted=draft if fallback else final
    expect_before_replay=got if fallback else result
    origin_fallback=len(expect_before_replay)<len(row['checked_tests'])
    if origin_fallback:
        baseline,_=run(orig,'start')
        if better(baseline,expect_before_replay):
            submitted=orig
            expect_before_replay=baseline
        else:origin_fallback=False
    save(d/'submitted.json',submitted)
    actual,_=run(submitted,'replay')
    expect=expect_before_replay
    good={n for n,v in actual.items() if v=='passed'}
    targets=set(row['FAIL_TO_PASS']);needed=set(row['checked_tests'])
    calls=[read(f) for f in d.glob('*.api')]
    total=sum(a['usage']['completion_tokens'] for a in calls)
    assert total<=4000
    metrics=dict(task=row['index'],config=p['proposal'],flow=p['flow'],targets=len(targets),fixed=len(targets&good),regress=len(needed-targets-good),complete=needed<=actual.keys(),passed=needed<=good,generated=total,input_tokens=sum(a['usage']['prompt_tokens'] for a in calls),rejected=len(list(d.glob('*.reject'))),truncated=sum(a['finish']=='length' for a in calls),fallback=fallback,origin_fallback=origin_fallback,replayed=(actual==expect))
    save(d/'metrics.json',metrics)
    print(metrics,flush=True)

if __name__=='__main__':
    jobs=[job for t in read(V/'accepted/tasks.json') if (V/'pilot'/str(t['index'])/'plans.json').exists() for job in plan(t)]
    assert len(jobs)==10
    with ThreadPoolExecutor(3) as pool:list(pool.map(work,jobs))
