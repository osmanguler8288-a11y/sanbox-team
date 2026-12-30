"""Aggregate the 2 x 2 calibration; no main experiment or held-out data."""
from campaign3 import *
def report():
    table=read(D/'calibration.json')
    rows=[read(f) for f in D.glob('v3.0-pilot-*/*/*/*/metrics.json')]
    assert len(rows)==72
    print('cap rounds F G S R tokens seconds reject truncate')
    for k,x in sorted(table.items()):
        print(k,*[round(x[name],5) for name in 'F G S R tokens seconds reject truncate'.split()])
    for key,values in [('cap',[4000,6000]),('rounds',[1,2]),('config',[0,3])]:
        for r in rows:
            r['cap']=int(r['protocol'].split('-')[-2]);r['rounds']=int(r['protocol'][-1])
        def paired(t):
            a,b=[stats([r for r in rows if r['task']==t and r[key]==v]) for v in values]
            assert a['n']==b['n']==12
            return [b[m]-a[m] for m in ['F','S','R','seconds']]
        deltas=[paired(t) for t in PILOT]
        print(key,'delta F S R seconds',*[round(mean(z),5) for z in zip(*deltas)],'F by task',[round(z[0],5) for z in deltas])
    print('selected',choose(table))
if __name__=='__main__':report()
