"""Compare actual outcomes of the two frozen plans. No training labels inferred."""
from tasks import *
import hashlib
from difflib import unified_diff
batch=sys.argv[1]
byid={r['instance_id']:r for r in rows()}
report=BASE/'reports'
pairs=[]
for line in (report/'pilot.jsonl').read_text().splitlines():
    chosen=json.loads(line)
    a=chosen['metrics']
    row=byid[a['task']]
    d=BASE/'runs'/batch/a['task']
    b=json.loads((d/'result.json').read_text())
    plan=chosen['planner']
    assert json.loads((d/'frozen.json').read_text())==plan['plans'][1-plan['pick']]['steps']
    def audit(directory,metrics):
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            path=Path(tmp)
            prepare(path,row)
            patch=directory/'candidate.patch'
            if patch.stat().st_size>1:subprocess.run(['git','apply','--whitespace=nowarn',str(patch)],cwd=path,check=True)
            assert test(path,row)==metrics['failed']
            return hashlib.sha256(patch.read_bytes()).hexdigest()
    altsha=audit(d,b)
    assert audit(BASE/'runs'/chosen['run']/a['task'],a)==chosen['sha256']
    def key(m):
        return (int(m['success']),-m['regressions'],m['fixed'])
    label='tie' if key(a)==key(b) else ('selected' if key(a)>key(b) else 'other')
    chosen.update(other_run=batch,other_metrics=b,other_sha256=altsha,quality_winner=label)
    pairs.append(chosen)
    print(a['task'][-8:],a['fixed'],b['fixed'],a['targets'],b['regressions'],b['members'],b['tokens'],label,flush=True)
assert len(pairs)==len(byid)
(report/'paired.jsonl').write_text(''.join(json.dumps(rec,ensure_ascii=False)+'\n' for rec in pairs))
