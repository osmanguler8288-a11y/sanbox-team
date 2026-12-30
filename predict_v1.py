"""Train and evaluate a within-task kernel ridge ranker. NumPy only."""
import collections,hashlib,json,re,sys
from pathlib import Path
import numpy as np
def features(t):
    p=t['plan'];flow=p['flow']
    out=collections.Counter()
    for i,item in enumerate(flow.split('-')):out[f'f{i}={item}']=1
    out['flow='+flow]=1
    out['size='+str(p['size'])]=1
    def bow(s):
        z=collections.Counter(re.findall(r'[a-z][a-z_0-9]+',s.lower()))
        return {k:1+np.log(v) for k,v in z.items()}
    return out,bow(t['requirement']),bow(' '.join(p.get(k,'') for k in ['lead','partner','review','integrate']))
def kernel(x,y,context=True):
    def cosine(a,b):
        return sum(v*b.get(k,0) for k,v in a.items())/max(1.,np.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values())))
    f=cosine(x[0],y[0])
    if not context:return f
    return f*(1+cosine(x[1],y[1]))+.35*cosine(x[2],y[2])
def rank(train,options,context=True):
    k=lambda u,v:np.array([[kernel(a,b,context) for b in v] for a in u])
    x=list(map(features,train));q=list(map(features,options))
    y=np.array([a['mean_reward'] for a in train])
    # Center candidates within each 6-plan task. No absolute difficulty signal.
    c=np.kron(np.eye(len(x)//6),np.eye(6)-np.ones((6,6))/6)
    alpha=c@np.linalg.solve(c@k(x,x)@c+np.eye(len(x)),c@y)
    raw=k(q,x)@alpha
    return (raw.reshape(-1,6)-raw.reshape(-1,6).mean(axis=1,keepdims=True)).ravel()
def evaluate(source,dest):
    dest.mkdir(exist_ok=True,parents=True)
    load=lambda name:[json.loads(l) for l in (source/name).read_text(encoding='utf8').splitlines()]
    ts=sorted(load('team_means.jsonl'),key=lambda r:(r['instance_id'],r['config_id']))
    rr=load('runs.jsonl')
    assert len(rr)==360 and len(ts)==120 and all(r['reproduced'] for r in rr)
    for t in ts:
        s=[r for r in rr if r['config_id']==t['config_id']]
        assert len(set(r['seed'] for r in s))==len(s)==3
        assert abs(t['mean_reward']-np.mean([r['reward'] for r in s]))<1e-7
    assert all(len(set(t['instance_id'] for t in ts[i:i+6]))==1 for i in range(0,120,6))
    y=np.array([t['mean_reward'] for t in ts]).reshape(-1,6)
    success=np.array([t['successes']/3 for t in ts]).reshape(-1,6)
    predictions={}; metrics={}
    def calc(key,p):
        weights=np.isclose(p,p.max(1,keepdims=True)).astype(float)
        weights/=weights.sum(1,keepdims=True)
        val=(weights*y).sum(1)
        delta=val-y.mean(1)
        blocks=collections.defaultdict(list)
        for j,t in enumerate(ts[::6]):blocks[t['prompt_group']].append(j)
        rng=np.random.default_rng(31415)
        sums=np.array([delta[ids].sum() for ids in blocks.values()])
        sizes=np.array(list(map(len,blocks.values())))
        ind=rng.integers(len(sizes),size=(5000,len(sizes)))
        ci=np.quantile(sums[ind].sum(1)/sizes[ind].sum(1),[.025,.975])
        metrics[key]=dict(mean_reward=float(val.mean()),pass_rate=float((weights*success).sum(1).mean()),delta_vs_random=float(delta.mean()),group_bootstrap_95=ci.tolist(),gap_to_observed_best=float((y.max(1)-val).mean()),wins=int((delta>1e-8).sum()))
        predictions[key]=p.ravel()
    calc('uniform',np.zeros_like(y));calc('first',np.tile([1,0,0,0,0,0],(20,1)))
    for flow in ('one-both-new','one-both-return'):
        sel=np.array([float(t['plan']['flow']==flow) for t in ts]).reshape(-1,6)
        assert np.all(sel.sum(1)==1);calc(flow,sel)
    calc('observed_best_reward',y)
    for field in ['prompt_group','repo']:
        for ctx in (False,True):
            pred=np.zeros(len(ts))
            for g in set(t[field] for t in ts):
                tr=[t for t in ts if t[field]!=g]; ids=[i for i,t in enumerate(ts) if t[field]==g]
                assert not {t['prompt_group'] for t in tr}&{ts[i]['prompt_group'] for i in ids}
                pred[ids]=rank(tr,[ts[i] for i in ids],ctx)
            calc(field+('_context' if ctx else '_flow'),pred.reshape(-1,6))
    for name,data in [('metrics',metrics),('model',[{k:t[k] for k in ['requirement','plan','mean_reward']} for t in ts]),('oof',[dict(config_id=t['config_id'],actual=t['mean_reward'],**{k:float(v[i]) for k,v in predictions.items() if k.startswith(('repo_','prompt_'))}) for i,t in enumerate(ts)])]:
        (dest/(name+'.json')).write_text(json.dumps(data,indent=1,ensure_ascii=False),encoding='utf8')
    for k,v in metrics.items():print(k,round(v['mean_reward'],4),round(v['pass_rate'],4),np.round(v['group_bootstrap_95'],4),v['wins'])
if __name__=='__main__':
    if sys.argv[1]=='rank':
        train,options=[json.loads(Path(f).read_text(encoding='utf8')) for f in sys.argv[2:4]]
        assert len(options)==6 and len({t['requirement'] for t in options})==1
        scores=rank(train,options)
        print(json.dumps(dict(relative_rewards=scores.tolist(),best=int(scores.argmax()))))
    else:evaluate(Path(sys.argv[1]),Path(sys.argv[2]))
