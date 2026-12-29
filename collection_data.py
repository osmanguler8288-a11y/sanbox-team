from tasks import BASE,DATA,prepare
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json,os,sys,tempfile,subprocess,zipfile,hashlib
ROOT=BASE/'collect'/'v1'
ROOT.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text())
def save(p,x):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(x,ensure_ascii=False,indent=1))
    tmp.replace(p)
def rows():
    return {str(t['row_idx']):t['row'] for t in read(DATA/'pool.json')}
def ten(row):return row['repo'].startswith('swesmith/jd__tenacity.')
def files(row):
    return ['tenacity/asyncio/__init__.py','tenacity/asyncio/retry.py'] if ten(row) else ['src/iniconfig/'+n for n in ['__init__.py','_parse.py','exceptions.py']]
def setup(path,row,broken=True):
    if not ten(row):return prepare(path,row,broken)
    with zipfile.ZipFile(DATA/'ten.zip') as z:
        for name in z.namelist():
            rel=Path(name).relative_to('tenacity-0d40e76f')
            if rel.parts and rel.parts[0] in ['tenacity','tests'] and name.endswith('.py') and '..' not in rel.parts:
                (path/rel).parent.mkdir(parents=True,exist_ok=True)
                (path/rel).write_bytes(z.read(name))
    if broken:subprocess.run(['git','apply','--whitespace=nowarn','-'],input=row['patch'].encode(),cwd=path,check=True)
def source(path,row):
    return {f:(path/f).read_text().splitlines() for f in files(row)}
def run(root,row):
    cmd=[sys.executable,'-ISB',str(BASE/'code'/('ten_worker.py' if ten(row) else 'isolate.py')),str(BASE/'deps')]
    p=subprocess.run(cmd,cwd=root,env={'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1','LC_ALL':'C.UTF-8'},text=True,errors='replace',stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
    got={s.split(' ',2)[2]:s.split(' ',2)[1] for s in p.stdout.splitlines() if s.startswith('RESULT ')}
    if p.returncode not in (0,1,2) or 'INTERNALERROR>' in p.stdout:raise RuntimeError(p.stdout[-500:])
    return got,p.stdout
def validate(item):
    key,r=item
    d=ROOT/key;d.mkdir(exist_ok=True)
    ft=set(r['FAIL_TO_PASS']);pt=set(r['PASS_TO_PASS'])
    assert not ft&pt and len(ft)>0
    check=[]
    for broken in [False,True]:
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            root=Path(tmp);setup(root,r,broken)
            for i in range(2):
                got,log=run(root,r)
                (d/f'check-{broken}-{i}.log').write_text(log)
                passed={k for k,v in got.items() if v=='passed'}
                failed={k for k,v in got.items() if v=='failed'}
                expected=ft if broken else set()
                check.append(dict(missing=sorted((ft|pt)-got.keys()),unexpected=sorted(((ft|pt)-expected)-passed),notfailed=sorted(expected-failed)))
    ok=not any(any(x.values()) for x in check)
    save(d/'validated.json',dict(ok=ok,checks=check,instance_id=r['instance_id'],patch=hashlib.sha256(r['patch'].encode()).hexdigest()))
    print(key,ok,len(ft),len(pt),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(6) as ex:list(ex.map(validate,rows().items()))
