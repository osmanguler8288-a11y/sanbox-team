import tempfile,unittest,subprocess
from unittest.mock import patch
from multi import edit,diff,Path,FILES,GROUPS

class Edits(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src={name:['x = 1','y = 2'] for name in FILES}

    def apply(self,raw):
        with patch('multi.call',return_value=raw):
            return edit(self.root,'case',self.src,GROUPS[0],'',500)

    def test_embedded_lines_roundtrip(self):
        changes=self.apply(r'{"edits":[{"file":"__init__.py","start":1,"end":2,"lines":["if True:\n    y = 2"]}]}')
        new={**self.src,**changes}
        path=self.root/'src/iniconfig/__init__.py'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'x = 1\ny = 2\n')
        subprocess.run(['git','apply','-'],input=diff(self.src,new).encode(),cwd=self.root,check=True)
        self.assertEqual(path.read_text(),'if True:\n    y = 2\n')
        self.assertEqual(self.src[FILES[0]][0],'x = 1')

    def test_out_of_scope(self):
        got=self.apply('{"edits":[{"file":"_parse.py","start":1,"end":2,"lines":[]}]}')
        self.assertEqual(got,{FILES[0]:self.src[FILES[0]]})
        self.assertTrue((self.root/'case.reject').exists())

    def test_overlap(self):
        self.apply('{"edits":[{"file":"__init__.py","start":1,"end":2,"lines":[]},{"file":"__init__.py","start":2,"end":2,"lines":[]}]}')
        self.assertTrue((self.root/'case.reject').exists())
