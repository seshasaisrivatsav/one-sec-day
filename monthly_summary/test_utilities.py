import os,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6 import QtWidgets
from monthly_summary import core,organizer,metadata
from monthly_summary.app import Window

class FixTests(unittest.TestCase):
 def test_hidden_probe(self):
  with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'ok',b'')) as run:
   self.assertEqual(core.reel.run(['ffprobe']),b'ok')
   self.assertTrue(run.call_args.kwargs['creationflags'] & subprocess.CREATE_NO_WINDOW)
 def test_timezone_month_rollover(self):
  row=dict(capture_local='2026-01-01T01:00:00+00:00',warnings='',kind='photo')
  with patch('monthly_summary.media_cache.cached',side_effect=lambda path,policy,produce:produce()),patch.object(core.reel,'describe',return_value=row):
   result=metadata.describe(Path('x.jpg'),'mobile','America/Chicago')
   self.assertEqual(result['capture_local'],'2025-12-31T19:00:00-06:00')
 def test_unknown_offset_keeps_clock(self):
  with patch('monthly_summary.media_cache.cached',side_effect=lambda path,policy,produce:produce()),patch.object(core.reel,'describe',return_value=dict(capture_local='2026-08-01T12:00:00',warnings='')):
   self.assertEqual(metadata.describe(Path('x.jpg'),'camera','Asia/Kolkata')['capture_local'],'2026-08-01T12:00:00+05:30')
 def test_crossyear_move_and_escape(self):
  with tempfile.TemporaryDirectory() as tmp:
   dump=Path(tmp)/'2026'/'Dump';dump.mkdir(parents=True)
   photo=dump/'2025-12-31_19-00-00.jpg';core.reel.Image.new('RGB',(20,20)).save(photo)
   plan=organizer.plan(dump,allow_other_years=True)
   self.assertEqual(len(plan['rows']),1)
   self.assertIn('2025',str(Path(plan['rows'][0]['destination']).relative_to(Path(tmp))))
   destination=plan['rows'][0]['destination'];plan['rows'][0]['destination']=str(Path(tmp)/'escape.jpg')
   with self.assertRaises(ValueError):organizer.move(plan,Path(tmp)/'journal')
   plan['rows'][0]['destination']=destination;organizer.move(plan,Path(tmp)/'journal')
   self.assertFalse(photo.exists());self.assertTrue(Path(destination).exists())
 def test_utilities_controls_and_worker(self):
  app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([]);window=Window();ui=window.utilities
  self.assertEqual(ui.utility.count(),7);self.assertFalse(ui.apply_button.isEnabled())
  with tempfile.TemporaryDirectory() as tmp:
   photo=Path(tmp)/'2026-07-01_12-00-00.jpg';core.reel.Image.new('RGB',(20,20)).save(photo)
   ui.utility.setCurrentIndex(3);ui.folder.setText(tmp);ui.preview()
   import time
   deadline=time.monotonic()+15
   while ui.job is not None and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
   self.assertIsNone(ui.job);self.assertEqual(ui.table.rowCount(),1)
   ui.timezone.setCurrentText('Asia/Kolkata');self.assertEqual(ui.table.rowCount(),0)
   ui.utility.setCurrentIndex(4);self.assertIn('Move',ui.apply_button.text());self.assertFalse(ui.month.isEnabled())
  window.close()
if __name__=='__main__':unittest.main()
