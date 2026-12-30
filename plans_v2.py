from expand import *
import plan20
from concurrent.futures import ThreadPoolExecutor
plan20.ROOT=V/'pilot'
items=[]
for x in read(V/'accepted/tasks.json'):
 if x['index'] in [37308,12204,13004,19722,11623]:
  key=str(x['index']);d=plan20.ROOT/key;d.mkdir(exist_ok=True,parents=True)
  save(d/'validated.json',read(V/'artifacts'/key/'confirmation.json'));items.append((key,x))
with ThreadPoolExecutor(4) as ex:list(ex.map(plan20.sample,items))
