"""Read-only, fail-closed guard before launching new services."""
from pathlib import Path
import ctypes as c,os,subprocess
def query(*args):
    return subprocess.check_output(['nvidia-smi',*args,'--format=csv,noheader,nounits'],
        timeout=10,text=True,stderr=subprocess.STDOUT).strip().splitlines()
def idle():
    rows=query('--query-gpu=index,memory.free,utilization.gpu')
    if len(rows)!=2:return False
    for row in rows:
        i,free,util=map(int,row.split(','))
        if free<25000 or util>=10:return False
        for pid in query('-i',str(i),'--query-compute-apps=pid'):
            proc=Path('/proc')/str(int(pid))
            args=(proc/'cmdline').read_bytes().split(b'\0')
            model=Path(__file__).resolve().parents[1]/'models/planner.gguf'
            if i!=0 or proc.stat().st_uid!=os.getuid() or os.fsencode(model) not in args or b'18438' not in args:return False
    lib=c.CDLL('libcuda.so.1')
    n=c.c_int()
    return lib.cuInit(0)==0 and lib.cuDeviceGetCount(c.byref(n))==0 and n.value==2
if __name__=='__main__':
    try:ready=idle()
    except Exception:ready=False
    raise SystemExit(0 if ready else 1)
