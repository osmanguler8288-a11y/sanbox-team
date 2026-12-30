"""Replay historical static calls from cache. No model service, repository execution or GPU."""
from campaign4 import *
from unittest.mock import patch
import worker4 as w

def replay():
    tasks={t['index']:t for f in ('tasks.json','extra.json') for t in read(D/f) if t['split']=='train'}
    checked=0
    for spec in manifest()['tasks']:
        if spec['group']!='target':continue
        t=tasks[spec['index']];stage=spec['stage']
        for seed in SEEDS:
            for arm,i,budget in [('A',3,FIXED),('solo',0,SOLO)]:
                src=D/f'v3.1-{stage}-4000-r1'/'train'/str(t['index'])/f'{i}-{seed}'
                old=read(src/'metrics.json')
                if list(src.glob('*.failure')):continue
                unconsumed=list(src.glob('*.api'))
                def cached(model,msg,schema,seed,limit,temp,**kw):
                    for path in unconsumed:
                        a=read(path)
                        if (msg,seed,schema,limit)==(a['prompt'],a['seed'],a['schema'],a['limit']):
                            unconsumed.remove(path)
                            return a
                    raise AssertionError('static call changed')
                def tests(path,selected):
                    assert selected==t['checked_tests']
                    lines={n:(path/n).read_text().splitlines() for n in t['files']}
                    for name,k in [('draft','draft'),('revise0_','revise0_'),('submitted','replay'),('source','baseline')]:
                        if (src/(k+'.tests')).exists() and read(src/(name+'.json'))==lines:
                            return read(src/(k+'.tests')),(src/(k+'.log')).read_text(),read(src/(k+'.rc'))
                    raise AssertionError('uncached source')
                with tempfile.TemporaryDirectory(dir=B) as tmp,patch.object(w,'api',cached),patch.object(w,'eval_tests',tests):
                    d=Path(tmp)/'trial'
                    r=execute(t,fixed()[i],budget,arm,seed,stage,d,18437)
                    verify(d,t,fixed()[i],budget,arm,seed)
                    assert not unconsumed
                    assert all(old[k]==r[k] for k in ['generated','prompt','sha','fixed','regress','rejected','truncated'])
                checked+=1
    print('static matches',checked)
if __name__=='__main__':replay()
