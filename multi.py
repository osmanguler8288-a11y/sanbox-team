"""Matched multi-module experiments. Run from code/ with the pilot environment."""
from tasks import BASE,DATA,prepare
import sys,json,subprocess,tempfile,time,difflib,traceback,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import urllib.request as http
FILES=('__init__.py','_parse.py','exceptions.py')
GROUPS=(FILES[:1],FILES[1:])
def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2))
def call(d,name,msg,budget):
    if name in ('worker0','worker1') and '--resume-workers' in sys.argv:
        cache=BASE/'runs'/sys.argv[sys.argv.index('--resume-workers')+1]/d.name
        if json.loads((d/'plans.json').read_text())!=json.loads((cache/'plans.json').read_text()): raise ValueError('different plans')
        saved=json.loads((cache/(name+'.api')).read_text())
        saved['from_batch']=cache.parent.name
        save(d/(name+'.api'),saved)
        return saved['choices'][0]['message']['content']
    body=dict(model='qwen',temperature=0,seed=42,max_tokens=budget,messages=[dict(role='user',content=msg)],response_format={'type':'json_object'},chat_template_kwargs={'enable_thinking':False})
    req=http.Request('http://127.0.0.1:18437/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+(BASE.parent/'qwen/.api-key').read_text().strip()})
    start=time.time()
    with http.build_opener(http.ProxyHandler({})).open(req,timeout=240) as r:
        a=json.load(r)
    a.update(start=start,end=time.time(),budget=budget,stage=name)
    save(d/(name+'.api'),a)
    print(d.name,name,a['usage']['completion_tokens'],round(a['end']-start,1),flush=True)
    return a['choices'][0]['message']['content']
def numbered(src):
    return ''.join('\n'+n+'\n'+'\n'.join(f'{i}: {l}' for i,l in enumerate(src[n],1)) for n in FILES)
def edit(d,name,src,scope,context,budget):
    msg=context+'\nNumbered source:'+numbered(src)+"""
Fix all defects in your assigned files, including unrelated regressions. Other files are read only. Return only JSON {"edits":[{"file":"_parse.py","start":5,"end":6,"lines":["    replacement"]}]}. Use inclusive original 1-based line ranges, no overlap, list of exact replacement lines without numbers. Preserve indentation. Use empty edits if already correct. No commentary. Allowed files: """+str(scope)
    raw=call(d,name,msg,budget)
    try:
        es=json.loads(raw)['edits']
        out={}
        for f in scope:
            lines=src[f].copy()
            prev=len(lines)+1
            for e in sorted([e for e in es if e['file']==f],key=lambda e:-e['start']):
                x,y=e['start'],e['end']
                if not 1<=x<=y<prev or not isinstance(e['lines'],list) or not all(isinstance(l,str) for l in e['lines']):raise ValueError('bad range')
                lines[x-1:y]=[part for value in e['lines'] for part in (value.splitlines() or [''])]
                prev=x
            out[f]=lines
        if any(e['file'] not in scope for e in es):raise ValueError('out of scope')
        return out
    except (TypeError,ValueError,KeyError) as e:
        save(d/(name+'.reject'),str(e))
        return {f:src[f] for f in scope}
def diff(a,b):
    return ''.join(''.join(difflib.unified_diff([l+'\n' for l in a[n]],[l+'\n' for l in b[n]],'a/src/iniconfig/'+n,'b/src/iniconfig/'+n)) for n in FILES)
def run_tests(root):
    cmd=[sys.executable,'-ISB',str(BASE/'code/isolate.py'),str(BASE/'deps')]
    p=subprocess.run(cmd,cwd=root,env={'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1','LC_ALL':'C.UTF-8'},text=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
    got={s.split(' ',2)[2]:s.split(' ',2)[1] for s in p.stdout.splitlines() if s.startswith('RESULT ')}
    if 'INTERNALERROR' in p.stdout or p.returncode not in (0,1,2):raise RuntimeError(p.stdout[-500:])
    return got,p.stdout
def verify(d,stage,row,patch):
    (d/(stage+'.patch')).write_text(patch)
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp)
        prepare(root,row)
        if patch:subprocess.run(['git','apply','--whitespace=nowarn','-'],input=patch,text=True,cwd=root,check=True)
        got,log=run_tests(root)
    (d/(stage+'.log')).write_text(log)
    targets=set(row['FAIL_TO_PASS'])
    reg=set(row['PASS_TO_PASS'])
    ok={k for k,v in got.items() if v=='passed'}
    m=dict(fixed=len(ok&targets),targets=len(targets),regress=len(reg-ok),passed=len(ok),collected=len(got),success=(targets|reg)<=ok,sha=hashlib.sha256(patch.encode()).hexdigest())
    save(d/(stage+'.score'),m)
    print(d.name,stage,m['fixed'],m['regress'],m['passed'],flush=True)
    errors=log.split(' FAILURES ')[-1] if ' FAILURES ' in log else log
    return '\nPublic pytest failures:\n'+'\n'.join(k for k,v in got.items() if v!='passed')+'\n'+errors[:2400]
def process(row,out):
    d=out/row['instance_id'][-8:]
    d.mkdir()
    save(d/'plans.json',dict(task=row['instance_id'],solo=[2000,2000],parallel=[1000,1000,2000],review=[1000,1000,550,1450],owners=GROUPS))
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp)
        prepare(root,row)
        orig={n:(root/'src/iniconfig'/n).read_text().splitlines() for n in FILES}
        tests=(root/'testing/test_iniconfig.py').read_text()
    context='Repair this Python INI library. Multiple modules have independent bugs. Issue: '+row['problem_statement']+'\nPublic specification and tests:\n'+tests
    with ThreadPoolExecutor(2) as pool:
        jobs=[pool.submit(edit,d,'worker'+str(i),orig,g,context,1000) for i,g in enumerate(GROUPS)]
        left,right=[j.result() for j in jobs]
    if left.keys()&right.keys() or left.keys()|right.keys()!=set(FILES):raise RuntimeError('ownership conflict')
    merged={**left,**right}
    feedback=verify(d,'parallel0',row,diff(orig,merged))
    review=call(d,'reviewer',context+'\nIndependently review this proposed source for logic bugs across modules. No edits. Return JSON {"findings":["file and precise fix"]}. Check boundary cases and public behavior.\n'+numbered(merged),550)
    with ThreadPoolExecutor(2) as pool:
        jobs={k:pool.submit(edit,d,k,merged,FILES,context+feedback+note,b) for k,note,b in [('parallel','',2000),('review','\nIndependent nonbinding advice: '+review,1450)]}
        for k,j in jobs.items():verify(d,k,row,diff(orig,j.result()))
    solo=edit(d,'solo0',orig,FILES,context,2000)
    fb=verify(d,'solo0',row,diff(orig,solo))
    final=edit(d,'solo',solo,FILES,context+fb,2000)
    verify(d,'solo',row,diff(orig,final))
def samples():return [x['row'] for x in json.loads((DATA/'multi.json').read_text())]
if __name__=='__main__':
    out=BASE/'runs'/time.strftime('multi-%Y%m%d-%H%M%S')
    out.mkdir()
    print(out,flush=True)
    for row in samples():
        if sys.argv[1:] and row['instance_id'][-8:] not in sys.argv: continue
        try:process(row,out)
        except Exception:
            traceback.print_exc()
            (out/(row['instance_id'][-8:]+'.error')).write_text(traceback.format_exc())
