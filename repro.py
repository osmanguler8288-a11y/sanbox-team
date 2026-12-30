"""Verify SWE-smith target tests and a sentinel subset of regression tests."""
from expand import *
import sys,tempfile,shutil,time
from concurrent.futures import ThreadPoolExecutor
Q=V/'artifacts'
def eval_tests(path,tests):
    cmd=[sys.executable,'-ISB',str(Path(__file__).with_name('suite_worker.py').resolve()),str(V/'env')]
    env=dict(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',LC_ALL='C.UTF-8',HOME=str(path/'.scratch'),TMPDIR=str(path/'.scratch'),PYTHONHASHSEED='1')
    try:
        a=subprocess.run(cmd,input=(json.dumps(tests)+'\n').encode(),cwd=path,env=env,timeout=32,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=a.stdout.decode('utf8','replace')
        got=dict(json.loads(l[5:]) for l in log.splitlines() if l.startswith('NODE '))
        return got,log[-4000:],a.returncode
    except (subprocess.TimeoutExpired,ValueError):return {},'timeout or invalid output',99
def trial(t):
    folder=Q/str(t['index'])
    folder.mkdir(exist_ok=True)
    if (folder/'check.json').exists():return read(folder/'check.json')['ok']
    repo=t['repo'].split('/')[-1];base=ROOT/repo
    ft=t['FAIL_TO_PASS']
    pts=sorted(t['PASS_TO_PASS'],key=lambda v:(v.split('::')[0] not in {x.split('::')[0] for x in ft},v))[:3]
    tests=ft+pts
    with tempfile.TemporaryDirectory(dir=V) as tmp:
        path=Path(tmp)
        def link(a,b):
            if str(Path(a).relative_to(base)) in t['files']:shutil.copyfile(a,b)
            else:os.link(a,b)
        shutil.copytree(base,path,dirs_exist_ok=True,copy_function=link)
        def run(kind):
            got,log,rc=eval_tests(path,tests)
            (folder/(kind+'.log')).write_text(log)
            save(folder/(kind+'.json'),got)
            expected={x:'failed' if kind.startswith('fault') and x in ft else 'passed' for x in tests}
            return rc==(1 if kind.startswith('fault') else 0) and got==expected
        ok=run('clean')
        stage='clean'
        if ok:
            subprocess.run(['git','apply','--whitespace=nowarn','-'],cwd=path,input=t['patch'].encode(),check=True)
            stage='fault';ok=run(stage)
        save(folder/'check.json',dict(ok=ok,stage=stage,tests=tests,repo=repo,id=t['instance_id']))
        return ok
def group(p):
    tasks=read(p);n=0
    for t in tasks[:int(sys.argv[1])]:
        if n>=12:break
        if trial(t):n+=1
    print(p.stem,n,flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(10) as e:
        list(e.map(group,sorted(p for p in (V/'pool').glob('*__*.json') if len(sys.argv)<3 or any(v in p.stem for v in sys.argv[2:]))))
