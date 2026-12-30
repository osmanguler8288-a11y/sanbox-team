"""Offline replay on unmodified V1 artifacts, without generating new responses."""
from collection_data import ROOT,rows,setup,source,read,save
from edit_guard import syntax,apply,advice
from collections import Counter
from pathlib import Path
import tempfile
def main():
    records=[];counts=Counter()
    for key,row in rows().items():
        with tempfile.TemporaryDirectory() as t:
            setup(Path(t),row);orig=source(Path(t),row)
        for result in (ROOT/key).glob('*/result.json'):
            d=result.parent;old=read(result)
            plan=read(d/'frozen.json')['plan']
            issues=[]
            for f in d.glob('*.api'):
                a=read(f)
                if f.stem=='audit':
                    if advice(a['raw'],a['finish']) is None:counts['ignored_review']+=1
                    continue
                scope=list(range(len(orig)))
                if plan['flow'].startswith('split'):
                    if f.stem=='lead':scope=[0]
                    if f.stem=='partner':scope=scope[1:]
                try:apply(read(d/'draft.json') if f.stem=='final' else orig,a['raw'],scope,a['finish'])
                except (ValueError,TypeError,IndexError) as e:issues.append([f.stem,str(e)[:160]])
            state='submitted'
            for which,x in [('submitted',read(d/'submitted.json')),('draft',read(d/'draft.json')),('original',orig)]:
                try:syntax(x);state=which;break
                except ValueError:state='invalid_input'
            counts[state]+=1
            counts['runs']+=1
            counts['prior_success_blocked']+=int(old['success'] and state!='submitted')
            counts['blocked_missing']+=int(old['missing']>0 and state!='submitted')
            records.append(dict(run=f'{key}/{d.name}',state=state,issues=issues))
    print(counts)
    save(ROOT.parents[1]/'v2/guard_replay.json',dict(counts=counts,records=records))
if __name__=='__main__':main()
