"""Re-evaluate saved diffs without running inference. Only trusted pilot outputs."""
from tasks import *
import hashlib
index={r['instance_id']:r for r in rows()}
records=[]
for batch in sys.argv[1:]:
    for f in sorted((BASE/'runs'/batch).glob('*/result.json')):
        r=json.loads(f.read_text())
        row=index[r['task']]
        patch=f.with_name('candidate.patch')
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            path=Path(tmp)
            prepare(path,row)
            if patch.stat().st_size>1:
                subprocess.run(['git','apply','--whitespace=nowarn',str(patch)],cwd=path,check=True)
            again=test(path,row)
            assert again==r['failed'],(r['task'],again)
        plan=json.loads(json.loads(f.with_name('planner.json').read_text())['choices'][0]['message']['content'])
        rec=dict(run=batch,model='Qwen3.8-27B-UD-Q4_K_M',requirement=row['problem_statement'],planner=plan,sha256=hashlib.sha256(patch.read_bytes()).hexdigest(),metrics=r)
        records.append(rec)
        print(batch,r['task'].split('__')[-1],r['members'],r['fixed'],r['targets'],r['regressions'],r['tokens'],r['reward'])
assert len(records)==len(index)==len(set(x['metrics']['task'] for x in records))
(BASE/'reports').mkdir(exist_ok=True)
(BASE/'reports'/'pilot.jsonl').write_text(''.join(json.dumps(rec,ensure_ascii=False)+'\n' for rec in records))
