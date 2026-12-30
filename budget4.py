"""4K ledger. In-flight reservations cannot be loaned. Only original shares recycle."""
from threading import RLock
from pathlib import Path
import json,os
TOTAL=4000
FIXED=dict(lead=1000,partner=1000,review=500,integration=1500)
SOLO=dict(lead=2000,integration=2000)
MIN=dict(lead=400,partner=400,review=200,integration=600)

def validate(payload):
    if type(payload)!=dict or set(payload)!={'total_budget','allocations'} or type(payload['total_budget'])!=int or payload['total_budget']!=TOTAL:
        raise ValueError('total')
    items=payload['allocations']
    if type(items)!=list or len(items)!=4:raise ValueError('stage count')
    a={}
    for v in items:
        if type(v)!=dict or set(v)!={'stage','token_budget'}:raise ValueError('fields')
        k,n=v['stage'],v['token_budget']
        if type(k)!=str or k not in MIN or k in a:raise ValueError('stage')
        if type(n)!=int or n%200 or n<MIN[k]:raise ValueError('quantum/minimum')
        a[k]=n
    if sum(a.values())!=TOTAL:raise ValueError('sum')
    return a

def atomic(path,data):
    tmp=path.with_name(path.name+'.tmp')
    with tmp.open('w',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)

class Ledger:
    def __init__(self,initial,dynamic,directory):
        if initial!=SOLO and initial!=FIXED:
            validate(dict(total_budget=TOTAL,allocations=[dict(stage=k,token_budget=v) for k,v in initial.items()]))
        self.initial=initial.copy()
        self.dynamic=dynamic
        self.lock=RLock()
        self.file=directory/'ledger.json'
        self.state=dict(dynamic=dynamic,initial=initial.copy(),left=initial.copy(),pool=0,spent=0,
                        pending={},calls={},closed={},events=[])
        if self.file.exists():
            self.state=json.loads(self.file.read_text(encoding='utf8'))
            if self.state['initial']!=initial or self.state['dynamic']!=dynamic:raise ValueError('ledger mismatch')
        self.check()
    def check(self):
        s=self.state
        balances=[*s['left'].values(),s['pool'],s['spent'],*[a['limit'] for a in s['pending'].values()]]
        if any(type(x)!=int or x<0 for x in balances) or sum(balances)!=TOTAL:raise RuntimeError('conservation')
        if s['spent']!=sum(c['used'] for c in s['calls'].values()):raise RuntimeError('spent mismatch')
    def commit(self,event):
        self.check()
        self.state['events'].append([event,self.state['spent'],self.state['pool']])
        atomic(self.file,self.state)
    def reserve(self,stage,tag,request,borrow=False):
        with self.lock:
            s=self.state
            if tag in s['calls'] or tag in s['pending'] or stage in s['closed']:raise RuntimeError('duplicate/closed')
            if any(a['stage']==stage for a in s['pending'].values()):raise RuntimeError('stage pending')
            if type(request)!=int or request<=0:raise ValueError('request')
            own=min(s['left'][stage],request)
            extra=min(s['pool'],request-own) if self.dynamic and borrow else 0
            if not own+extra:raise RuntimeError('empty')
            s['left'][stage]-=own;s['pool']-=extra
            s['pending'][tag]=dict(stage=stage,own=own,extra=extra,limit=own+extra)
            self.commit('reserve '+tag)
            return own+extra
    def settle(self,tag,used,finish):
        with self.lock:
            s=self.state
            if tag in s['calls']:
                a=s['calls'][tag]
                if used!=a['used'] or finish!=a['finish']:raise RuntimeError('cache mismatch')
                return
            a=s['pending'][tag]
            if type(used)!=int or not 0<=used<=a['limit']:raise ValueError('overrun')
            reuse=max(0,used-a['own'])
            s['left'][a['stage']]+=max(0,a['own']-used)
            s['pool']+=a['extra']-reuse
            s['spent']+=used
            s['calls'][tag]=dict(s['pending'].pop(tag),used=used,reuse=reuse,finish=finish)
            self.commit('settle '+tag)
    def close(self,stage):
        with self.lock:
            s=self.state
            if stage in s['closed']:return
            if any(a['stage']==stage for a in s['pending'].values()):raise RuntimeError('in flight')
            credit=s['left'][stage] if self.dynamic else 0
            s['pool']+=credit;s['left'][stage]-=credit
            s['closed'][stage]=credit
            self.commit('close '+stage)
    def summary(self):
        with self.lock:
            self.check()
            s=self.state
            if s['pending'] or set(s['closed'])!=set(self.initial):raise RuntimeError('incomplete')
            stats={}
            for k,n in self.initial.items():
                calls=[v for v in s['calls'].values() if v['stage']==k]
                stats[k]=dict(initial=n,spent=sum(v['used'] for v in calls),returned=s['closed'][k],
                              granted=sum(v['extra'] for v in calls),reused=sum(v['reuse'] for v in calls),
                              left=s['left'][k],truncated=sum(v['finish']=='length' for v in calls))
            recycled=sum(s['closed'].values())
            reused=sum(v['reused'] for v in stats.values())
            if recycled-reused!=s['pool']:raise RuntimeError('pool mismatch')
            return dict(stages=stats,recycled=recycled,reused=reused,unused=TOTAL-s['spent'],spent=s['spent'])
