"""Read-only audit. Run with the existing server data layout."""
from collection_data import BASE,ROOT,read,rows
from predict_v1 import rank,np
from reward3 import components,DEFAULT
import tasks,json,collections,itertools
from pathlib import Path
v=BASE/'v2'
load=lambda f:[json.loads(l) for l in f.read_text().splitlines()]
plans=sorted(load(ROOT/'export/team_means.jsonl'),key=lambda t:(t['instance_id'],t['config_id']))
rs=load(ROOT/'export/runs.jsonl')
oo={x['config_id']:x for x in read(v/'predictor/oof.json')}
pool=rows()
def vector(r,n,changed=True):
    tok=r['generated']+r['prompt']
    f=r['fixed']/r['targets']
    g=r['regress']/n
    x=components(r['fixed'],r['targets'],r['regress'],n,tok,r['seconds'],not r['missing'],changed)
    return [f,g,r['success'],tok,r['seconds'],10000*f/tok,bool(r['rejects']),bool(r['truncated']),bool(r['missing']),r['reward'],np.dot(DEFAULT,x),*x]
data=[]
for p in plans:
    k,i=p['config_id'].split('-')
    rr=sorted([r for r in rs if r['config_id']==p['config_id']],key=lambda r:r['rep'])
    assert [r['seed'] for r in rr]==[1709,2879,3559]
    for r in rr:
        d=ROOT/k/("p%s-s%s"%(i,r['rep']))
        assert r['reproduced'] and read(d/'replay.json')['match'] and all(r[a]==b for a,b in read(d/'result.json').items())
        data.append(vector(r,len(pool[k]['PASS_TO_PASS']),bool((d/'solution.patch').stat().st_size)))
a=np.array(data).reshape(20,6,3,-1)
m=a.mean(2)
assert len(rs)==360 and np.allclose(m[:,:,9].flatten(),[p['mean_reward'] for p in plans])
def mask(fn):return np.array([fn(p) for p in plans]).reshape(20,6)
def weights(z):
    w=np.isclose(z,z.max(1,keepdims=True))
    return w/w.sum(1,keepdims=True)
def pick(z):return (weights(z)[:,:,None]*m).sum(1)
random=m.mean(1)
first=m[:,0]
groups=np.array([t['prompt_group'] for t in plans[::6]])
def ci(x,labels):
    b=[x[labels==l] for l in sorted(set(labels))]
    idx=np.random.default_rng(1729).integers(len(b),size=(10000,len(b)))
    z=np.array(list(map(sum,b)))[idx].sum(1)/np.array(list(map(len,b)))[idx].sum(1)
    return '%.3f [%.3f,%.3f]'%(x.mean(),*np.quantile(z,[.025,.975])) if len(b)>1 else 'NA'
def line(name,x,ref,labels,n):
    y=x.mean(0)
    print('|',name,'|',len(x),'/',n,'|',' | '.join('%.4f'%i if np.isfinite(i) else 'NA' for i in y[:11]),'|',ci((x-ref)[:,0],labels),'|')
def header():
    print('|组|题/可选配置数|F|G|S|Token|秒|F/万Token|拒绝|截断|缺测|旧R|新R|配对ΔF 95% CI|')
    print('|'+'---|'*14)
print('# 历史实验离线复核\n\n## V1 对随机六选一的配对差\n')
header()
pol={'uniform':random,'first':first}
for flow in ['one-both-new','one-both-return']:
    pol[flow]=pick(mask(lambda t:t['plan']['flow']==flow))
for field in ['prompt_group','repo']:
    pol[field+' old']=pick(mask(lambda t:oo[t['config_id']][field+'_context']))
    pred=np.zeros(120)
    for g in sorted({t[field] for t in plans}):
        ids=[i for i,t in enumerate(plans) if t[field]==g]
        train=[dict(t,mean_reward=m[i//6,i%6,10]) for i,t in enumerate(plans) if t[field]!=g]
        assert not {p['prompt_group'] for p in train}&{plans[i]['prompt_group'] for i in ids}
        pred[ids]=rank(train,[plans[i] for i in ids])
    pol[field+' retrain']=pick(pred.reshape(20,6))
for j in [0,9,10]:
    pol['oracle '+str(j)]=pick(m[:,:,j])
    pol['held seed '+str(j)]=np.mean([(weights(np.delete(a,k,axis=2).mean(2)[:,:,j])[:,:,None]*a[:,:,k]).sum(1) for k in range(3)],0)
for name,x in pol.items():line(name,x,random,groups,20 if name.startswith('one') else 120)
print('\n## 对首选的配对差及新净收益差\n')
for name,x in pol.items():
    print('-',name,ci(x[:,0]-first[:,0],groups),'/ ΔR',ci(x[:,10]-first[:,10],groups))
print('\n## 仅限存在该方案的任务，对同题随机方案\n')
header()
for attr in ['size','flow','developers','support','integration']:
    def key(t):
        p=t['plan']
        return str(p[attr]) if attr in p else p['flow'].split('-')[['developers','support','integration'].index(attr)]
    for s in sorted(set(map(key,plans))):
        w=mask(lambda p:key(p)==s)
        ok=w.any(1)
        line(attr+' '+s,pick(w)[ok],random[ok],groups[ok],w.sum())
print('\n## 排名敏感度\n')
def compare(name,x,y):
    i,j=np.triu_indices(6,1)
    d=lambda q:q[:,i]-q[:,j]
    print('-',name,'最优集合变化',int((weights(x)!=weights(y)).any(1).sum()),'/20，严格逆序',int((d(x)*d(y)<-1e-12).sum()),'/300，按右侧选的 F / 新 R',np.round(pick(y).mean(0)[[0,10]],4))
compare('F vs old',m[:,:,0],m[:,:,9])
compare('F vs new',m[:,:,0],m[:,:,10])
compare('old vs new',m[:,:,9],m[:,:,10])
for w in [(1,0,-.5,-.1,-.05),(.5,.5,-.5,-.1,-.05),(.8,.2,-1,-.1,-.05),(.8,.2,-.25,-.1,-.05),(.8,.2,-.5,0,0),(.8,.2,-.5,-.2,-.1),(.8,.2,-.5,-.1,0)]:
    compare('new vs '+str(w),m[:,:,10],m[:,:,11:]@w)
print('\n## 独立协议，配对差相对各段第一行\n')
def segment(dic):
    header()
    ref=np.array(next(iter(dic.values())))
    for name,z in dic.items():
        line(name,np.array(z),ref,np.arange(len(z)),len(z))
    print()
na=float('nan')
def vec(r,n,sec=na):
    t=r['generated']+r['prompt'];f=r['fixed']/r['targets']
    return [f,r['regress']/n,r['success'],t,sec,1e4*f/t,bool(r['rejected']) if r['rejected']!=None else na,bool(r['truncated']),0,r.get('reward',na),np.dot(DEFAULT,components(r['fixed'],r['targets'],r['regress'],n,t,sec)) if np.isfinite(sec) else na]
old={t['instance_id']:len(t['PASS_TO_PASS']) for t in tasks.rows()}
for batches in [['143434'],['143526+143648','153534']]:
    dic={}
    for b in batches:
        dic[b]=[]
        for f in sorted([p for part in b.split('+') for p in (BASE/'runs'/('20261229-'+part)).glob('*/result.json')],key=lambda f:f.parent.name):
            r=read(f)
            dic[b].append(vec(dict(r,generated=r['tokens'],prompt=r['input_tokens'],regress=r['regressions'],rejected=None,truncated=any(read(e)['choices'][0]['finish_reason']=='length' for e in f.parent.glob('edit*.json'))),old[r['task']],r['seconds']))
    segment(dic)
multi=read(next((BASE/'reports').glob('audit*json')))
counts={r['row']['instance_id'][-8:]:len(r['row']['PASS_TO_PASS']) for r in read(BASE/'data/multi.json')}
segment({s:[vec(z[s],counts[k]) for k,z in multi.items()] for s in ['solo','blind','parallel','review','solo0','parallel0']})
dic={'pilot first':[],'pilot predictor':[]}
for d in sorted((v/'pilot').glob('*/decision.json')):
    p=read(d)
    assert p['best']==p['chosen'][1]
    for name,i in zip(dic,p['chosen']):
        r=read(d.parent/f'cfg{i}/metrics.json')
        assert r['complete'] and r['replayed']
        dic[name].append(vec(dict(r,prompt=r['input_tokens'],success=r['passed']),3))
segment(dic)
