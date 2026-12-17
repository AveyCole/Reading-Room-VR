from transfer import *
from unittest.mock import patch
import unittest

class Library(unittest.TestCase):
    def test_merge(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            for f in ['empty','one','both','same']:(base/f).mkdir()
            def example(i):
                return dict(title='Title '+str(i),author='Smith',genre='Books',size=600,data=zlib.compress(bytes([i])*600),cover=b'',uid=bytes([i])*8)
            a,b=example(1),example(2)
            self.assertEqual(merge(base/'empty',base/'one',[a,a]),1)
            self.assertEqual(merge(base/'one',base/'both',[a,b]),1)
            self.assertEqual(merge(base/'both',base/'same',[a,b]),0)
            self.assertEqual((base/'both/texts.bin').read_bytes(),a['data']+b['data'])
            self.assertIn(a['uid'],(base/'both/catalog.bin').read_bytes())
            (base/'one/texts.bin').write_bytes(b'')
            with self.assertRaises(ValueError):merge(base/'one',base/'same',[b])

if __name__=='__main__':unittest.main()
