import tempfile,unittest
from pathlib import Path
from monthly_summary import core
class UnreadableTests(unittest.TestCase):
 def test_explicit_rename_only_fallback_preserves_bytes(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);p=root/'broken.jpg';original=b'not a jpeg';p.write_bytes(original)
   sources=[dict(path=d,type='auto',kind='auto')]
   for fallback,allow in [(False,False),(False,True),(True,False)]:
    rows,issues=core.scan(sources,'',modified_fallback=fallback,allow_unreadable_fallback=allow)
    self.assertFalse(rows);self.assertEqual(len(issues),1)
   rows,issues=core.scan(sources,'',modified_fallback=True,allow_unreadable_fallback=True)
   self.assertFalse(issues);self.assertEqual(len(rows),1);self.assertIn('UNREADABLE / UNVERIFIED',rows[0]['warnings'])
   core.rename(rows,root/'journal');self.assertEqual(Path(rows[0]['path']).read_bytes(),original)
if __name__=='__main__':unittest.main()
