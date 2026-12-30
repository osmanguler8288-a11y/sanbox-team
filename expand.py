"""Materialize scoped multi-file SWE-smith candidates. No repository code is run."""
from pathlib import Path
import json,zipfile,subprocess,re,hashlib,collections,os,ast
from concurrent.futures import ThreadPoolExecutor
V=Path(__file__).resolve().parents[1]/'v2'
ROOT=V/'work'
def read(f):return json.loads(f.read_text())
def save(f,x):
    s=f.with_suffix('.tmp');s.write_text(json.dumps(x,ensure_ascii=False));s.replace(f)
def digest(b):return hashlib.sha256(b).hexdigest()
def load(kinds=('.combine_module',)):
    import pyarrow.parquet as pq
    catalog=read(V/'pool/meta2.json')
    assert catalog['sha']=='ea6d7173829c7ec8fa16c22055699ff2e9188091'
    archives={p.stem for p in (V/'archives').glob('*.zip')}
    ix=0;count=0
    for p,m in zip(sorted((V/'pool').glob('model*.pq')),catalog['siblings'][2:]):
        assert digest(p.read_bytes())==m['lfs']['sha256']
        pf=pq.ParquetFile(p)
        for b in pf.iter_batches(batch_size=250):
            idcol=b.column('instance_id').to_pylist();repos=b.column('repo').to_pylist()
            for j,k in enumerate(idcol):
                if not any(kind in k for kind in kinds) or repos[j].split('/')[-1] not in archives:continue
                x=b.slice(j,1).to_pylist()[0]
                x['index']=ix+j
                yield x;count+=1
            ix+=b.num_rows
    print('scanned',ix,count,flush=True)
def safe(n):
    p=Path(n)
    return not p.is_absolute() and not '..' in p.parts and not n.startswith('-')
def unpack(repo):
    path=ROOT/repo
    if (path/'.ready').exists():return
    path.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(V/'archives'/(repo+'.zip')) as z:
        for n in z.namelist():
            if n.endswith('/') or '/' not in n:continue
            rel=n.split('/',1)[1]
            if not safe(rel) or '.git' in Path(rel).parts or z.getinfo(n).file_size>16000000:continue
            dest=path/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(z.read(n))
    (path/'.ready').touch()
def validate(x,min_files=2):
    r=x['repo'].split('/')[-1]
    root=ROOT/r
    patch=x['patch']
    files=re.findall(r'^diff --git a/(\S+) b/\1$',patch,re.M)
    if len(set(files))<min_files or len(files)!=patch.count('diff --git ') or not all(safe(f) and f.endswith('.py') and not set(Path(f).parts)&{'tests','test','testing'} and (root/f).is_file() for f in files):return
    if any(t in patch for t in ['new file mode','deleted file mode','rename from','GIT binary patch']):return
    ft=x['FAIL_TO_PASS'];pt=x['PASS_TO_PASS']
    if not ft or not pt or not x['problem_statement'].strip() or len(ft)>150 or set(ft)&set(pt):return
    if len(patch)>40000 or not all(safe(t.split('::')[0]) and (root/t.split('::')[0]).is_file() for t in ft):return
    a=subprocess.run(['git','apply','--check','--whitespace=nowarn','-'],cwd=root,input=patch.encode(),capture_output=True)
    if a.returncode:return
    x.update(files=files,source_bytes=sum((root/f).stat().st_size for f in files),sha=digest(patch.encode()))
    return x
if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(unpack,[p.stem for p in (V/'archives').glob('*.zip')]))
        data=collections.defaultdict(list)
        for t in pool.map(validate,load()):
            if t:data[t['repo'].split('/')[-1]].append(t)
    for r,x in data.items():
        x.sort(key=lambda a:(len(a['FAIL_TO_PASS'])>16,a['source_bytes']>70000,len(a['FAIL_TO_PASS'])<2,len(a['patch'])))
        save(V/'pool'/(r+'.json'),x)
        print(r,len(x),flush=True)
