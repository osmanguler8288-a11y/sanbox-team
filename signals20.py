"""Per-task quality signal audit. Do not turn equal outcomes into preferences."""
from collection_data import *
import csv
from collections import Counter
from statistics import mean
import shutil
def summarize(dest):
    load=lambda name:[json.loads(l) for l in (dest/name).read_text().splitlines()]
    groups=load('team_means.jsonl')
    runs=load('runs.jsonl')
    assert len(groups)==120 and len(runs)==360
    per=[]
    for key,row in rows().items():
        items=[t for t in groups if t['instance_id']==row['instance_id']]
        outcomes=[r for r in runs if r['instance_id']==row['instance_id']]
        assert len(items)==6 and len(outcomes)==18
        sc=[t['successes'] for t in items]
        best=[t['config_id'] for t in items if t['successes']==max(sc)]
        counts=Counter(r['sha'] for r in outcomes)
        status=('pass_diff' if min(sc)!=max(sc) else 'partial_diff' if len({(sum(r['fixed'] for r in outcomes if r['config_id']==t['config_id']),sum(r['regress'] for r in outcomes if r['config_id']==t['config_id'])) for t in items})>1 else 'quality_tie')
        if not all(r['reproduced'] for r in outcomes):status='check_replay'
        per.append(dict(row_index=key,instance=row['instance_id'],repository=row['repo'],prompt_group=items[0]['prompt_group'],seen_in_pilot=int(key in ('998','1005')),target_count=len(row['FAIL_TO_PASS']),passes=sum(sc),min_passes_of_3=min(sc),max_passes_of_3=max(sc),pass_leaders=' '.join(best) if min(sc)!=max(sc) else '',avg_fixed_low=round(min(t['mean_fixed'] for t in items),4),avg_fixed_high=round(max(t['mean_fixed'] for t in items),4),patches=len(counts),invalid_edits=sum(len(r['rejects']) for r in outcomes),missing_tests=sum(bool(r['missing']) for r in outcomes),signal=status))
    with (dest/'task_signals.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(per[0]));w.writeheader();w.writerows(per)
    print(Counter(p['signal'] for p in per))
    print('Any pass:',[(p['row_index'],p['passes']) for p in per if p['passes']])
    print('Distinct submissions per task:',sum(p['patches'] for p in per))
    print('Job success and reproducibility:',sum(r['success'] for r in runs),sum(r['reproduced'] for r in runs))
    print('Token totals:',sum(r['prompt'] for r in runs),sum(r['generated'] for r in runs))
    print('Invalid edits affected:',sum(bool(r['rejects']) for r in runs),'truncation affected:',sum(bool(r['truncated']) for r in runs))
if __name__=='__main__':
    from quality20 import package
    summarize(ROOT/'export')
    package()
