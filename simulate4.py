"""CPU-only end-to-end artificial responses. No inference, no experiment files."""
import tempfile,json
from unittest.mock import patch
from pathlib import Path
import campaign4 as c,worker4 as w
from test_budget4 import auto,payload
from budget4 import SOLO,FIXED,atomic
from report4 import report

def fake(model,msg,schema,seed,limit,temp,**kw):
    if model=='planner':
        raw=json.dumps(payload(auto) if seed%100 else payload(FIXED))
    elif 'findings' in schema['properties']:raw='{"findings":[]}'
    elif seed in c.SEEDS:raw='{'
    else:raw='{"edits":[]}'
    return dict(seed=seed,raw=raw,usage=dict(prompt_tokens=77,completion_tokens=limit if raw=='{' else 28),
                finish='length' if raw=='{' else 'stop',start=1,end=2)
def simulate():
    with tempfile.TemporaryDirectory() as tmp,patch.object(w,'api',fake),patch.object(c,'api',fake),patch.object(w,'eval_tests',return_value=({'a':'failed','b':'passed'},'failed',1)),patch.object(w.subprocess,'run'),patch.object(w,'ROOT',Path(tmp)),patch.object(w,'V',Path(tmp)):
        root=Path(tmp);repo=root/'example';repo.mkdir()
        for f in ['x.py','y.py']:(repo/f).write_text('x = 1\ny = 2\n')
        specs=[]
        for i,stage in enumerate(['main','extra']):
            folder=root/str(i);folder.mkdir()
            t=dict(index=i,repo='example',problem_statement='repair',files=['x.py','y.py'][:2-i],patch='',checked_tests=['a','b'],FAIL_TO_PASS=['a'],split='train')
            specs.append(dict(index=i,stage=stage,group=['target','random'][i]))
            with patch.object(c,'api',side_effect=lambda *a,**kw:dict(fake(*a,**kw),raw='{}')):
                tmpdir=folder/'fallback';tmpdir.mkdir()
                fallback=c.proposal('repair',[5],c.fixed()[3],i,tmpdir,i)
                assert fallback['fallback'] and fallback['allocation']==FIXED
            plan=c.proposal('repair',[5],c.fixed()[3],i,folder,i)
            assert len(plan['errors'])==1 and plan['allocation']==auto
            records=[]
            for arm in c.ARMS:
                for seed in c.SEEDS:
                    p=c.fixed()[0 if arm=='solo' else 3]
                    a=SOLO if arm=='solo' else FIXED if arm in 'AB' else auto
                    d=folder/f'{arm}-{seed}'
                    w.execute(t,p,a,arm,seed,stage,d,18437)
                    r=c.verify(d,t,p,a,arm,seed)
                    if arm!='solo':
                        log=c.read(d/'ledger.json')
                        assert log['calls']['lead1']['extra']==(a['partner']-28 if arm in 'BD' else 0)
                    with patch.object(w,'api',side_effect=AssertionError('unexpected reissue')):
                        (d/'metrics.json').unlink()
                        w.execute(t,p,a,arm,seed,stage,d,18437)
                        assert c.verify(d,t,p,a,arm,seed)['generated']==r['generated']
                    records.append(r)
            atomic(folder/'verified.json',records)
        atomic(root/'manifest.json',dict(config=c.CFG,tasks=specs))
        report(root)
        assert (root/'report.md').read_text().count('interaction')==2
        print('30 synthetic runs + 30 cache resumes, both reports verified')
if __name__=='__main__':simulate()
