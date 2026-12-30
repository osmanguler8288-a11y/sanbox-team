from collection_data import *
from collect20 import evaluate
from expand import V
from collections import Counter
m=[]
def replay(rec):
 d=ROOT/rec['run'];k=d.parent.name
 state=rec['state']
 if not read(d/'result.json')['missing']:return None
 if state=='submitted':
  from edit_guard import syntax
  try:syntax(read(d/'draft.json'));state='draft'
  except ValueError:state='original'
 row=rows()[k]
 if state=='draft':src=read(d/'draft.json')
 else:
  with tempfile.TemporaryDirectory(dir=BASE) as tmp:
   root=Path(tmp);setup(root,row);src=source(root,row)
 folder=V/'recovery'/rec['run']
 folder.mkdir(parents=True,exist_ok=True)
 score,_=evaluate(folder,row,src,'guard')
 if score['missing'] and state=='draft':
  with tempfile.TemporaryDirectory(dir=BASE) as tmp:
   root=Path(tmp);setup(root,row);src=source(root,row)
  score,_=evaluate(folder,row,src,'last_resort')
  state='original'
 return dict(run=rec['run'],state=state,**score)
with ThreadPoolExecutor(5) as pool:
 m=[x for x in pool.map(replay,read(V/'guard_replay.json')['records']) if x]
save(V/'recovery.json',m)
print(len(m),sum(not r['missing'] for r in m),sum(r['success'] for r in m),sum(r['fixed'] for r in m))
