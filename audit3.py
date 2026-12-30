"""Static preflight and unattended collection progress, without replaying old jobs."""
from collect3 import *
from campaign3 import check

def preflight():
    import urllib.request
    rows=read(D/'tasks.json')+read(D/'extra.json')
    assert len(rows)==len({x['index'] for x in rows})==len({x['prompt_group'] for x in rows})==len({x['sha'] for x in rows})
    assert len({(t['repo'],t['split']) for t in rows})==len({t['repo'] for t in rows})
    def inspect(t):
        files=t['files']
        assert len(set(t['checked_tests']))==len(t['FAIL_TO_PASS'])+3
        assert set(t['checked_tests'])-set(t['FAIL_TO_PASS'])<=set(t['PASS_TO_PASS'])
        assert digest(t['patch'].encode())==t['sha']
        with tempfile.TemporaryDirectory(dir=D) as tmp:
            path=Path(tmp)
            for f in files:
                (path/f).parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(ROOT/t['repo'].split('/')[-1]/f,path/f)
            subprocess.run(['git','apply','--whitespace=nowarn','-'],input=t['patch'].encode(),check=True,cwd=tmp)
            src={f:(path/f).read_text().splitlines() for f in files}
            syntax(src)
            msg=t['problem_statement'][:2200]
            req=urllib.request.Request('http://127.0.0.1:18437/tokenize',data=json.dumps(dict(content=msg+view(src,msg,22500))).encode(),headers={'Authorization':'Bearer '+(V.parent.parent/'qwen/.api-key').read_text().strip(),'Content-Type':'application/json'})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=90) as resp:return len(json.load(resp)['tokens'])
    with ThreadPoolExecutor(2) as e:counts=list(e.map(inspect,rows))
    print(len(rows),max(counts),sum(n>10500 for n in counts))
    save(D/'preflight.json',counts)

def progress():
    for stage in ('pilot','main','extra'):
        files=list(D.glob('v3.*-'+stage+'-*/*/*/*/metrics.json'))
        if not files:continue
        rows=[read(f) for f in files]
        print(stage,len(rows),'verified replays',sum(r['replayed'] for r in rows),'truncated',sum(bool(r['truncated']) for r in rows),'rejected',sum(bool(r['rejected']) for r in rows))
        if stage!='pilot':
            train=[read(f) for f in files if f.parents[2].name=='train']
            counts=collections.Counter(r['task'] for r in train)
            complete=[r for r in train if counts[r['task']]==18]
            if complete:
                for i in range(6):print(i,stats([r for r in complete if r['config']==i]))
    print('batches',len(list(D.glob('batch-*.json'))),'complete',(D/'complete.json').exists())
if __name__=='__main__':
    if 'preflight' in sys.argv:preflight()
    else:progress()
