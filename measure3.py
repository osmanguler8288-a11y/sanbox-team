"""Task-macro scoreboard. Default scope is training only."""
from collect3 import D,read,SEEDS,stats
import sys,collections
import numpy as np
def compare(stage,split):
    groups=collections.defaultdict(dict)
    for f in D.glob(f'v3.1-{stage}-*/{split}/*/*/metrics.json'):
        r=read(f)
        key=(r['config'],r['seed'])
        assert r['replayed'] and key not in groups[r['task']]
        groups[r['task']][key]=r
    expected={(i,s) for i in range(6) for s in SEEDS}
    done=[g for g in groups.values() if set(g)==expected]
    print(stage,split,'paired tasks',len(done),'partial tasks excluded',len(groups)-len(done))
    if not done:return
    assert len(set(r['protocol'] for g in done for r in g.values()))==1
    print('repos',len(set(g[0,SEEDS[0]]['repo'] for g in done)))
    ix=np.random.default_rng(8288).integers(len(done),size=(5000,len(done)))
    for i in range(6):
        rows=[g[i,s] for g in done for s in SEEDS]
        delta=[]
        for g in done:
            def vec(r):return np.array([r['components'][0],r['reward'],r['components'][1]])
            delta.append(np.mean([vec(g[i,s])-vec(g[0,s]) for s in SEEDS],axis=0))
        delta=np.array(delta)
        print('arm',i,stats(rows))
        print('vs solo F R S',delta.mean(0),'95% task CI',np.quantile(delta[ix].mean(1),[.025,.975],axis=0) if len(done)>1 else 'NA')
if __name__=='__main__':
    for stage in ('main','extra'):compare(stage,sys.argv[1] if len(sys.argv)>1 else 'train')
