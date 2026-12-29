"""Replay from patches, or add a matched second pass without pytest feedback."""
from multi import BASE,FILES,prepare,run_tests,samples,edit,verify,diff,save
from pathlib import Path
import tempfile,sys,subprocess,json,hashlib
from concurrent.futures import ThreadPoolExecutor

def read(f):return json.loads(f.read_text())
def restore(root,row,patch):
    prepare(root,row)
    if patch.strip():
        subprocess.run(['git','apply','--whitespace=nowarn','-'],input=patch,text=True,cwd=root,check=True)
def blind(d,row):
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp)
        prepare(root,row)
        def source():return {n:(root/'src/iniconfig'/n).read_text().splitlines() for n in FILES}
        orig=source()
        patch=(d/'parallel0.patch').read_text()
        if patch.strip():subprocess.run(['git','apply','--whitespace=nowarn','-'],input=patch,text=True,cwd=root,check=True)
        tests=(root/'testing/test_iniconfig.py').read_text()
        context='Repair this Python INI library. Multiple modules have independent bugs. Issue: '+row['problem_statement']+'\nPublic specification and tests:\n'+tests
        merged=source()
    if (d/'blind.api').exists():raise FileExistsError(d)
    result=edit(d,'blind',merged,FILES,context,2000)
    verify(d,'blind',row,diff(orig,result))

def audit(d,row):
    task=d.name
    result={}
    for k,steps in dict(solo0=['solo0'],solo=['solo0','solo'],parallel0=['worker0','worker1'],parallel=['worker0','worker1','parallel'],review=['worker0','worker1','reviewer','review'],blind=['worker0','worker1','blind']).items():
        patch=(d/(k+'.patch')).read_text()
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            root=Path(tmp)
            restore(root,row,patch)
            got,_=run_tests(root)
        good={t for t,v in got.items() if v=='passed'}
        f=set(row['FAIL_TO_PASS'])
        p=set(row['PASS_TO_PASS'])
        record=read(d/(k+'.score'))
        assert record==dict(fixed=len(f&good),targets=len(f),regress=len(p-good),passed=len(good),collected=len(got),success=(f|p)<=good,sha=hashlib.sha256(patch.encode()).hexdigest()),(task,k)
        api=[read(d/(s+'.api')) for s in steps]
        used=sum(a['usage']['completion_tokens'] for a in api)
        inp=sum(a['usage']['prompt_tokens'] for a in api)
        overlap=max(0,min(a['end'] for a in api[:2])-max(a['start'] for a in api[:2])) if 'worker0' in steps else 0
        cap=sum(a['budget'] for a in api)
        assert used<=cap<=4000
        result[k]=dict(**record,generated=used,prompt=inp,max_tokens=cap,overlap_s=round(overlap,2),rejected=[s for s in steps if (d/(s+'.reject')).exists()],truncated=[s for s,a in zip(steps,api) if a['choices'][0]['finish_reason']=='length'])
    return result

if __name__=='__main__':
    batches=[BASE/'runs'/n for n in sys.argv[2:]]
    dirs={}
    for row in samples():
        key=row['instance_id'][-8:]
        d=next(d/key for d in reversed(batches) if (d/key/'parallel0.score').exists())
        assert read(d/'plans.json')['task']==row['instance_id']
        dirs[d]=row
    if sys.argv[1]=='blind':
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda pair:blind(*pair),dirs.items()))
    elif sys.argv[1]=='audit':
        results={d.name:audit(d,row) for d,row in dirs.items()}
        save(BASE/'reports'/('audit-'+batches[0].name+'.json'),results)
        for k,v in results.items():
            print(k,[(s,r['fixed'],r['regress'],r['passed'],r['generated'],r['truncated'],r['rejected']) for s,r in v.items()])
    else:raise ValueError('select blind or audit')
