import unittest,tempfile,random,threading,json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from budget4 import *

def payload(a):
    return dict(total_budget=4000,allocations=[dict(stage=k,token_budget=v) for k,v in a.items()])
auto=dict(lead=1600,partner=800,review=400,integration=1200)
class Conservation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
    def test_allocations(self):
        self.assertEqual(validate(payload(auto)),auto)
        for z in [FIXED,dict(auto,lead=1500),dict(auto,review=0,integration=1600),dict(auto,partner=True),dict(auto,partner=1000),dict(auto,x=0)]:
            with self.assertRaises(ValueError):validate(payload(z))
        z=payload(auto);z['allocations'][1]['stage']='lead'
        with self.assertRaises(ValueError):validate(z)
    def test_concurrent(self):
        l=Ledger(FIXED,True,self.d)
        b=threading.Barrier(2)
        def first(k):
            self.assertEqual(l.reserve(k,k,4000,True),1000)
            b.wait(timeout=5)
            l.settle(k,500,'stop');l.close(k)
        with ThreadPoolExecutor(2) as e:list(e.map(first,['lead','partner']))
        with ThreadPoolExecutor(2) as e:amounts=list(e.map(lambda k:l.reserve(k,k,4000,True),['review','integration']))
        self.assertEqual(sum(amounts),3000)
        for k,n in zip(['review','integration'],amounts):
            l.settle(k,n,'length');l.close(k)
        self.assertEqual(l.summary()['spent'],4000)
        self.assertEqual(l.summary()['reused'],1000)
    def test_unknown(self):
        l=Ledger(FIXED,True,self.d)
        l.reserve('lead','request',650)
        l=Ledger(FIXED,True,self.d)
        with self.assertRaises(RuntimeError):l.reserve('lead','request',650)
        with self.assertRaises(RuntimeError):l.close('lead')
        with self.assertRaises(ValueError):l.settle('request',651,'length')
        self.assertEqual(l.state['pending']['request']['limit'],650)
        l.settle('request',600,'stop');l.settle('request',600,'stop')
        self.assertEqual(l.state['spent'],600)
    def test_transfer(self):
        for dyn in [True,False]:
            d=self.d/str(dyn);d.mkdir()
            l=Ledger(FIXED,dyn,d)
            for k,n in [('partner',100),('lead',650)]:
                l.reserve(k,k,650);l.settle(k,n,'length' if n==650 else 'stop')
            l.close('partner')
            self.assertEqual(l.reserve('lead','retry',4000,True),1250 if dyn else 350)
            self.assertEqual(l.state['left']['integration'],1500)
    def test_random(self):
        g=random.Random(717)
        for i in range(100):
            d=self.d/str(i);d.mkdir()
            a=g.choice([auto,FIXED,SOLO])
            l=Ledger(a,i%2==0,d)
            for k in a:
                for j in range(2):
                    n=l.reserve(k,k+str(j),int(.65*a[k]) if not j else 4000,True)
                    x=g.randrange(n+1)
                    l.settle(k+str(j),x,'length' if x==n else 'stop')
                    if not l.state['left'][k]:break
                l.close(k)
            q=l.summary()
            self.assertEqual(q['spent']+q['unused'],4000)
            self.assertLessEqual(q['reused'],q['recycled'])
            if i%2:self.assertEqual(q['reused'],0)
