"""Additional matched contrasts and cost diagnostics. Run on server."""
import contextlib,io
with contextlib.redirect_stdout(io.StringIO()):
    from history3 import *
print('## Additional paired contrasts\n')
def summarize(label,x,g):
    print('|',label,'|',len(g),'|',' | '.join(ci(x[:,i],g) for i in [0,1,2,3,4,10]),'|')
print('|contrast|n|F|G|S|tokens|seconds|R|')
print('|---|---|---|---|---|---|---|---|')
for key,x in pol.items():
    if key!='uniform':summarize(key+' vs random',x-random,groups)
for key in ['prompt_group','repo']:
    summarize(key+' retrain vs old',pol[key+' retrain']-pol[key+' old'],groups)
for field,lo,hi in [(0,'one','split'),(1,'tests','both'),(1,'review','both'),(2,'return','new')]:
    delta=[];ids=[]
    for i in range(20):
        lookup={t['plan']['flow']:m[i,j] for j,t in enumerate(plans[6*i:6*i+6])}
        pairs=[]
        for f,x in lookup.items():
            a0=f.split('-')
            if a0[field]!=lo:continue
            a0[field]=hi
            k='-'.join(a0)
            if k in lookup:pairs.append(lookup[k]-x)
        if pairs:delta.append(np.mean(pairs,0));ids.append(groups[i])
    if delta:summarize(hi+' vs '+lo,np.array(delta),np.array(ids))
print()
print('All contrasts use task means. Workflow pairs match the other two topology fields. Role descriptions can still differ.')
print('Intervals are percentile bootstrap estimates grouped by exact requirement. They condition on the observed fitted choices.')
