import os,tempfile,unittest
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
from monthly_summary import metadata,core,organizer
class FallbackTests(unittest.TestCase):
 def test_opt_in_and_timezone(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'unknown.jpg';core.reel.Image.new('RGB',(20,20)).save(p)
   t=datetime(2026,7,21,11,3,44,tzinfo=ZoneInfo('America/Chicago')).timestamp();os.utime(p,(t,t))
   self.assertFalse(metadata.describe(p,'camera')['capture_local'])
   row=metadata.describe(p,'camera',modified_fallback=True)
   self.assertEqual(row['capture_local'],'2026-07-21T11:03:44-05:00');self.assertIn('DATE MODIFIED FALLBACK',row['warnings'])
   self.assertEqual(metadata.describe(p,'camera','UTC',True)['capture_local'],'2026-07-21T16:03:44+00:00')
 def test_capture_date_wins(self):
  with patch('monthly_summary.media_cache.cached',side_effect=lambda path,policy,produce:produce()),patch.object(core.reel,'describe',return_value=dict(capture_local='2026-01-01T12:00:00',warnings='',date_source='EXIF')):
   row=metadata.describe(Path('not-on-disk.jpg'),'camera',modified_fallback=True)
   self.assertEqual(row['date_source'],'EXIF');self.assertNotIn('FALLBACK',row['warnings'])
 def test_bad_media_still_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'bad.jpg';p.write_bytes(b'not an image')
   with self.assertRaises(Exception):metadata.describe(p,'camera',modified_fallback=True)
 def test_rename_and_organize(self):
  with tempfile.TemporaryDirectory() as d:
   dump=Path(d)/'2026'/'Dump';dump.mkdir(parents=True);p=dump/'unknown.jpg';core.reel.Image.new('RGB',(20,20)).save(p)
   t=datetime(2026,7,21,11,3,44,tzinfo=ZoneInfo('America/Chicago')).timestamp();os.utime(p,(t,t))
   rows,_=core.scan([dict(path=str(dump),type='camera',kind='photo')],'2026-07',modified_fallback=True)
   self.assertEqual(rows[0]['proposed_name'],'2026-07-21_11-03-44.jpg')
   plan=organizer.plan(dump,modified_fallback=True);self.assertEqual(len(plan['rows']),1);self.assertIn('7 Jul 2026',plan['rows'][0]['destination']);self.assertTrue(p.exists())
if __name__=='__main__':unittest.main()
