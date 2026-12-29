import json,os,tempfile,subprocess,zipfile,sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
DATA=BASE/'data'
def rows():
    return [r['row'] for file in ['sample','more1010.json'] for r in json.loads((DATA/file).read_text())['rows']]
def prepare(path,row,broken=True):
    with zipfile.ZipFile(DATA/'repo.zip') as z:
        for name in z.namelist():
            rel=Path(name).relative_to('iniconfig-16793ead')
            if rel.parts and rel.parts[0] in ('src','testing') and not z.getinfo(name).is_dir():
                file=path/rel
                file.parent.mkdir(exist_ok=True,parents=True)
                file.write_bytes(z.read(name))
    if broken:
        subprocess.run(['git','apply','--whitespace=nowarn','-'],input=row['patch'],text=True,cwd=path,check=True)
def test(path,row,probe=False):
    cmd=[sys.executable,'-ISB',str(BASE/'code/isolate.py'),str(BASE/'deps')]
    if probe:cmd+=['--probe']
    p=subprocess.run(cmd,cwd=path,env={'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1','LC_ALL':'C.UTF-8'},text=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
    if probe or p.returncode not in (0,1): print(p.stdout[-1100:])
    if probe:
        p.check_returncode()
        return
    got={s.split(' ',2)[2]:s.split(' ',2)[1] for s in p.stdout.splitlines() if s.startswith('RESULT ')}
    want=set(row['FAIL_TO_PASS']+row['PASS_TO_PASS'])
    if not want.issubset(got) or len(got)!=42 or p.returncode not in (0,1):
        print(p.stdout[-500:],len(got),len(want),list(want-set(got))[:2]);raise ValueError('test mismatch')
    if os.getenv("AUDIT_ALL"): print("full suite",row["instance_id"][-8:],sum(v=="passed" for v in got.values()),len(got))
    return sorted(k for k,v in got.items() if v!="passed" and k in want)
if __name__=='__main__':
    for row in rows():
        for broken in [False,True]:
            with tempfile.TemporaryDirectory(dir=BASE) as tmp:
                path=Path(tmp)
                prepare(path,row,broken)
                test(path,row,True)
                for i in range(2):
                    fail=test(path,row)
                    print(row['instance_id'],broken,i,len(fail),len(row['FAIL_TO_PASS']),flush=True)
                    assert fail==sorted(row['FAIL_TO_PASS'] if broken else [])
