import json,unittest
from edit_guard import apply,advice,better
class TestSafeEdits(unittest.TestCase):
    def setUp(self):
        self.src={'a.py':['def f():','    return 1'],'b.py':['x = 2']}
    def change(self,a,b,line):
        return dict(file=0,start=a,end=b,lines=[line])
    def test_multiline(self):
        raw=json.dumps(dict(edits=[self.change(2,2,"    x = 2\n    return x")]))
        self.assertEqual(apply(self.src,raw,[0])['a.py'][-1],'    return x')
        self.assertEqual(self.src['a.py'][1],'    return 1')
    def test_bad_edits(self):
        e=self.change(2,2,"    return 1")
        for group in [[e,e],[dict(e,file=1)],[dict(e,start=0)],[dict(e,end=3)],[self.change(2,2,"return 1")]]:
            with self.assertRaises(ValueError):apply(self.src,json.dumps(dict(edits=group)),[0])
    def test_length(self):
        with self.assertRaises(ValueError):apply(self.src,'{"edits":[]}',[0],'length')
        self.assertIsNone(advice('{"findings":["test"]}','length'))
        self.assertIsNone(advice('{"findings":[','stop'))
    def test_regression(self):
        self.assertTrue(better({'a':'passed'},{'a':'failed'}))
        self.assertTrue(better({'a':'failed'},{}))
