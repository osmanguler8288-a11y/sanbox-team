"""Only measure observed credit available at a retry. Do not extrapolate repairs."""
from campaign4 import *
from budget4 import FIXED

def opportunities():
    for scope in ['main','extra']:
        rows=[]
        for f in sorted((D/'diag/cache').glob(scope+'*.json')):
            for r in read(f):
                if r['arm']!=3:continue
                slots={s['role']:s for s in r['slots']}
                assert all(s['cap']==FIXED['integration' if k=='revise0_' else k] for k,s in slots.items())
                inc=0;tr=0;retry=0
                for k,peer in [('lead','partner'),('partner','lead')]:
                    x=slots[k]['calls'];y=slots[peer]['calls']
                    if len(x)==2 and len(y)==1 and not y[0]['bad']:
                        inc+=1000-y[0]['out']
                        tr+=int(x[0]['tr'])
                        retry+=int(x[1]['tr'])
                rows.append((r['task'],r['tr'],inc,tr,retry,r['out'],r['inp']))
        print(scope,len(set(x[0] for x in rows)),len(rows),'truncated runs',sum(x[1] for x in rows),
              'peer credit opportunities',sum(x[2]>0 for x in rows),'available',sum(x[2] for x in rows),
              'first truncated with credit',sum(x[3] for x in rows),'retry truncated with credit',sum(x[4] for x in rows),
              'mean output',round(mean(x[5] for x in rows),1),'mean input',round(mean(x[6] for x in rows),1))
if __name__=='__main__':opportunities()
