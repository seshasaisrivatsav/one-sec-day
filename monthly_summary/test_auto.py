import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from monthly_summary import core,detection
class AutoTests(unittest.TestCase):
 def test_metadata_beats_folder(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/'CAMERA_UPLOADS';root.mkdir();p=root/'image.jpg'
   exif=core.reel.Image.Exif();exif[271]='Apple';exif[272]='iPhone 16';core.reel.Image.new('RGB',(20,20)).save(p,exif=exif)
   self.assertEqual(detection.detect(p)[0],'mobile')
 def test_video_model_and_unknown(self):
  with patch.object(core.reel,'probe',return_value={'format':{'tags':{'com.apple.quicktime.model':'iPhone 15'}}}):self.assertEqual(detection.detect(Path('a.mov'))[0],'mobile')
  with patch.object(core.reel,'probe',return_value={}):self.assertEqual(detection.detect(Path('a.mp4'))[0],'unknown')
  self.assertEqual(detection.classify_device(['Sony','ILCE-7M3']),'camera')
  self.assertEqual(detection.classify_device(['Sony','Xperia']),'mobile')
 def test_mixed_scan_fallback_and_collision(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/'CAMERA_UPLOADS';root.mkdir()
   for name in ['a.jpg','b.jpg']:core.reel.Image.new('RGB',(20,20)).save(root/name);os.utime(root/name,(1784653424,1784653424))
   (root/'v.mp4').write_bytes(b'video');(root/'notes.txt').write_text('keep')
   info={'streams':[{'codec_type':'video','index':0,'duration':'2'}],'format':{'tags':{'creation_time':'2026-07-21T11:03:44Z'}}}
   with patch.object(core.reel,'probe',return_value=info):
    rows,issues=core.scan([dict(path=str(root),type='auto',kind='auto')],'',modified_fallback=True)
   self.assertFalse(issues);self.assertEqual(len(rows),3);self.assertEqual({r['kind'] for r in rows},{'video','photo'})
   self.assertEqual(len({r['proposed_name'] for r in rows}),3)
   self.assertTrue(any('DATE MODIFIED FALLBACK' in r['warnings'] for r in rows))
   core.rename(rows,Path(d)/'journal');self.assertTrue((root/'notes.txt').exists())
 def test_ambiguous_video_clock_skipped(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'v.mp4';p.write_bytes(b'video')
   info={'streams':[{'codec_type':'video','index':0,'duration':'2'}],'format':{'tags':{'creation_time':'2026-07-21T11:03:44Z'}}}
   with patch.object(core.reel,'probe',return_value=info):rows,issues=core.scan([dict(path=d,type='auto',kind='auto')],'',modified_fallback=True)
   self.assertFalse(rows);self.assertIn('Phone/camera unknown',issues[0]['reason'])
if __name__=='__main__':unittest.main()
