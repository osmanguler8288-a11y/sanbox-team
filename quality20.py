"""Summarize v1 without converting failures, ambiguous ties or queues to labels."""
from collection_data import *
from statistics import mean
from collections import Counter
import csv,shutil,sys
def package(strict=True):
    dest=ROOT/'export'
    plans=[json.loads(l) for l in (dest/'plans.jsonl').read_text().splitlines()]
    runs=[json.loads(l) for l in (dest/'runs.jsonl').read_text().splitlines()]
    groups=[json.loads(l) for l in (dest/'team_means.jsonl').read_text().splitlines()]
    if strict:
        assert len(runs)==len(set((r['config_id'],r['seed']) for r in runs))==360
        assert len(plans)==len(groups)==120 and all(r['reproduced'] is not None for r in runs)
    byid={p['config_id']:p for p in plans}
    entries=[]
    for r in runs:
        k,i=r['config_id'].split('-')
        loc=ROOT/k/('p'+i+'-s'+str(r['rep']))
        log=(loc/'submission.log').read_text()
        status='scored'
        if r['missing']:
            status=next((e for e in ['IndentationError','SyntaxError','TabError','ImportError','NameError','AttributeError','TypeError','ValueError','timeout','ModuleNotFoundError','RecursionError'] if e in log),'other_incomplete')
        if not r['reproduced']:status='unverified'
        plan=byid[r['config_id']]
        calls=[read(file) for file in loc.glob('*.api')]
        assert all(x['model']=='qwen' for x in calls)
        assert sum(x['usage']['completion_tokens'] for x in calls)==r['generated']
        entries.append(dict(config_id=r['config_id'],rep=r['rep'],seed=r['seed'],repository=plan['repo'],flow=r['flow'],agents=r['size'],status=status,success=int(r['success']),fixed=r['fixed'],targets=r['targets'],regress=r['regress'],input_tokens=r['prompt'],output_tokens=r['generated'],truncated=r['truncated'],invalid_edits=len(r['rejects']),reward=r['reward'],seconds=r['seconds'],reproduced=r['reproduced']))
    if entries:
        with (dest/'quality.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(entries[0]));w.writeheader();w.writerows(entries)
    distribution=Counter(r['status'] for r in entries)
    summary=[]
    for repo in sorted({p['repo'] for p in plans}):
        rr=[r for r in entries if r['repository']==repo]
        if not rr:continue
        summary.append([repo,len(rr),sum(r['success'] for r in rr),round(100*mean(r['fixed']/r['targets'] for r in rr),2),sum(r['status']!='scored' for r in rr)])
    print(summary,distribution,flush=True)
    save(dest/'quality.json',dict(repository_columns=['repository','runs','success','mean_target_pct','incomplete_or_unverified'],repositories=summary,status=distribution,prior_pilot_rows=[998,1005],duplicate_prompt_rows=[[1068,1071]],planner='Qwen2.5-3B-Instruct Q4_K_M',executor='Qwen3.8-27B-UD-Q4_K_M',seeds=[1709,2879,3559]))
    if strict:
        shutil.copyfile(BASE/'code/COLLECTION.md',dest/'README.md')
        (dest/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(dest.iterdir()) if p.name!='SHA256SUMS' and p.is_file()))
        print(shutil.make_archive(str(BASE/'reports'/'Sandbox-Team-360'),'zip',dest))
if __name__=='__main__':package('--partial' not in sys.argv)
