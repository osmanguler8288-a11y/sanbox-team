"""Make run-level and plan-level training data. Keep observed outcomes out of planner inputs."""
from collection_data import *
from collect20 import evaluate
from collections import Counter
from statistics import mean,pstdev
import time
def write_lines(p,items):
    tmp=p.with_suffix('.part')
    with open(tmp,'w',encoding='utf8') as f:
        for x in items:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
    tmp.replace(p)
def replay(pair):
    d,r=pair
    f=d/'result.json'
    if not f.exists():return
    m=read(f)
    sha=hashlib.sha256(f.read_bytes()+(d/'submitted.json').read_bytes()).hexdigest()
    cache=d/'replay.json'
    if cache.exists() and read(cache)['digest']==sha:return
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp)
        setup(root,r)
        sub=read(d/'submitted.json')
        patch=(d/'solution.patch').read_bytes()
        assert hashlib.sha256(patch).hexdigest()==m['sha']
        # Exact source snapshots remain authoritative for no-op/empty files.
        if patch:subprocess.run(['git','apply','--whitespace=nowarn','-'],input=patch,cwd=root,check=True)
        if source(root,r)!=sub:raise RuntimeError(str(d))
    score,_=evaluate(d,r,sub,'replay')
    save(cache,dict(digest=sha,score=score,match=all(m[k]==v for k,v in score.items())))
def export(check=False):
    tasks=rows()
    paths=[(ROOT/k/f'p{i}-s{s}',r) for k,r in tasks.items() for i in range(6) for s in range(3)]
    if check:
        with ThreadPoolExecutor(5) as pool:list(pool.map(replay,paths))
    plans=[];runs=[];summary=[];notes=[];counts=Counter()
    for key,row in tasks.items():
        directory=ROOT/key
        options=read(directory/'plans.json')
        assert len(options)==len(set(p['flow'] for p in options))==6
        prompt=row['problem_statement']
        group=hashlib.sha256(prompt.encode()).hexdigest()
        for idx,p in enumerate(options):
            rid=key+'-'+str(idx)
            data=dict(config_id=rid,instance_id=row['instance_id'],repo=row['repo'],prompt_group=group,requirement=prompt,plan=p)
            plans.append(data)
            metrics=[]
            for rep,seed in enumerate([1709,2879,3559]):
                path=directory/f'p{idx}-s{rep}'
                if not (path/'result.json').exists():
                    if (path/'ERROR').exists():notes.append([rid,rep,'error'])
                    continue
                m=read(path/'result.json')
                assert m['seed']==seed and m['plan']==idx and m['instance_id']==data['instance_id'] and read(path/'frozen.json')['plan']==p
                matched=read(path/'replay.json')['match'] if (path/'replay.json').exists() else None
                if matched is False:notes.append([rid,rep,'replay_mismatch'])
                if m['missing']:notes.append([rid,rep,'incomplete_tests'])
                metrics.append(m)
                counts.update({'runs':1,'success':int(m['success']),'truncated_calls':m['truncated'],'rejected_calls':len(m['rejects']),'reproduced':int(matched is True),'generated':m['generated'],'prompt':m['prompt']})
                runs.append(dict(config_id=rid,rep=rep,reproduced=matched,**m))
            if len(metrics)==3:
                vals=[x['reward'] for x in metrics]
                summary.append(dict(**data,successes=sum(x['success'] for x in metrics),mean_reward=mean(vals),std_reward=pstdev(vals),mean_tokens=mean(x['generated'] for x in metrics),distinct_patches=len({x['sha'] for x in metrics}),mean_fixed=mean(x['fixed']/x['targets'] for x in metrics)))
    dest=ROOT/'export';dest.mkdir(exist_ok=True)
    for name,items in [('plans',plans),('runs',runs),('team_means',summary)]:write_lines(dest/(name+'.jsonl'),items)
    info=dict(counts=counts,issues=notes,plans=len(plans),complete_teams=len(summary),tasks=len(tasks),groups=len({p['prompt_group'] for p in plans}),time=time.time())
    save(dest/'status.json',info)
    print(time.ctime(),counts,len(summary),'issues',len(notes),flush=True)
    return len(runs)
if __name__=='__main__':
    if '--watch' in sys.argv:
        for _ in range(480):
            if export(True)==360:break
            time.sleep(60)
    else:export('--verify' in sys.argv)
