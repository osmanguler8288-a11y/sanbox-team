import unittest
from reward3 import components,score
from edit_guard import apply
class RewardTests(unittest.TestCase):
    def test_missing(self):
        self.assertEqual(score(components(5,5,0,3,0,0,False)),-.5)
    def test_noop(self):
        self.assertLess(score(components(3,3,0,3,500,3,changed=False)),0)
    def test_regression(self):
        x=components(3,3,1,4,100000,900)
        self.assertEqual(x,(1,0,.25,1,1))
        self.assertAlmostEqual(score(x),.525)
        self.assertEqual(score(x,(1,0,0,0,0)),1)
    def test_invalid(self):
        for a in [(1,0,0,3),(2,1,0,3),(1,1,4,3),(1,1,0,0)]:
            with self.assertRaises(ValueError):components(*a,0,0)
    def test_zero(self):
        self.assertEqual(score(components(0,2,0,3,0,0)),0)
    def test_nonoverlap(self):
        self.assertEqual(apply({'s':['x=1','y=2']},'{"edits":[{"file":0,"start":1,"end":1,"lines":["x=5"]},{"file":0,"start":2,"end":2,"lines":["y=7"]}]}',[0]),{'s':['x=5','y=7']})
