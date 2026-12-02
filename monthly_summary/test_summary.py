import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from monthly_summary import core
from PySide6 import QtWidgets
from monthly_summary.app import Window

class SummaryTests(unittest.TestCase):
    def setUp(self):
        preferences=patch('monthly_summary.summary_services.load_preferences',return_value={})
        saving=patch('monthly_summary.summary_ui.services.save_json')
        preferences.start();saving.start();self.addCleanup(preferences.stop);self.addCleanup(saving.stop)
    def test_order_collision_and_idempotent_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);mobile=root/'phone';camera=root/'camera';mobile.mkdir();camera.mkdir()
            for path in [mobile/'a.jpg',mobile/'b.jpg',camera/'c.jpg']:
                core.reel.Image.new('RGB',(80,60),'red').save(path)
            sources=[dict(path=str(mobile),type='mobile',kind='photo'),dict(path=str(camera),type='camera',kind='photo')]
            def describe(p,s):return dict(path=str(p),source=s['type'],kind='photo',capture_local='2026-07-02T12:00:00' if p.name=='c.jpg' else '2026-07-01T12:00:00',duration=0)
            with patch.object(core.reel,'describe',side_effect=describe):rows,issues=core.scan(sources,'2026-07')
            self.assertFalse(issues);self.assertEqual(len({r['proposed_name'] for r in rows}),3)
            core.rename(rows,root/'journal.jsonl')
            names=[r['path'] for r in rows];core.rename(rows,root/'journal.jsonl');self.assertEqual(names,[r['path'] for r in rows])
            again,issues=core.scan(sources,'2026-07');self.assertFalse(issues)
            self.assertTrue(all(Path(r['path']).name==r['proposed_name'] for r in again))
    def test_unknown_date_and_month_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ['unknown.jpg','2026-06-01_12-00-00.jpg','2026-07-01_12-00-00.jpg']:core.reel.Image.new('RGB',(30,30)).save(root/name)
            rows,issues=core.scan([dict(path=tmp,type='mobile',kind='photo')],'2026-07')
            self.assertEqual(len(rows),1);self.assertEqual(len(issues),2)
            self.assertTrue(any(r['path']=='Month filter' for r in issues))
    def test_changed_source_and_collision_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'old.jpg';p.write_bytes(b'first');stat=p.stat()
            row=dict(path=str(p),proposed_name='new.jpg',size=stat.st_size,mtime_ns=stat.st_mtime_ns)
            (p.parent/'new.jpg').write_bytes(b'existing')
            with self.assertRaises(ValueError):core.rename([row],p.parent/'journal.jsonl')
            self.assertEqual(p.read_bytes(),b'first');p.write_bytes(b'changed contents')
            with self.assertRaises(ValueError):core.unchanged(row)
    def test_video_first_across_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ['2026-07-03_12-00-00.mp4','2026-07-02_12-00-00.mp4','2026-07-01_12-00-00.jpg']:(root/name).write_bytes(b'x')
            def describe(p,s):return dict(path=str(p),source=s['type'],kind='photo' if p.suffix=='.jpg' else 'video',capture_local=p.stem.replace('_','T').replace('12-00-00','12:00:00'),duration=2)
            with patch.object(core.reel,'describe',side_effect=describe):rows,_=core.scan([dict(path=tmp,type='mobile',kind='photo'),dict(path=tmp,type='camera',kind='video')],'2026-07')
            self.assertEqual([r['kind'] for r in rows],['video','video','photo'])
            self.assertIn('07-02',rows[0]['path'])
    def test_full_4k_export_audio_silence_photo_and_caption_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video=root/'2026-07-01_12-00-00.mp4';silent=root/'2026-07-02_12-00-00.mp4';photo=root/'2026-07-03_12-00-00.jpg'
            ff=core.reel.tool('ffmpeg')
            core.reel.run([ff,'-v','error','-f','lavfi','-i','color=blue:s=320x180:r=30','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','6.2','-c:v','libx264','-c:a','aac','-y',video])
            core.reel.run([ff,'-v','error','-f','lavfi','-i','color=green:s=320x180:r=30','-t','1.1','-c:v','libx264','-y',silent])
            core.reel.Image.new('RGB',(320,180),'red').save(photo)
            rows,issues=core.scan([dict(path=tmp,type='camera',kind='video'),dict(path=tmp,type='mobile',kind='photo')],'2026-07');self.assertFalse(issues)
            events=[];out=core.export(rows,root/'summary.mp4',photo_seconds=1,progress=lambda *a:events.append(a))
            info=core.reel.probe(out);stream=core.reel.video_stream(info)
            self.assertEqual((stream['width'],stream['height']),(3840,2160));self.assertEqual(int(stream['nb_frames']),249)
            self.assertEqual(stream['avg_frame_rate'],'30/1');self.assertTrue(any(s['codec_type']=='audio' for s in info['streams']))
            def pixels(t):return np.frombuffer(core.reel.run([ff,'-v','error','-ss',str(t),'-i',out,'-frames:v','1','-vf','scale=384:216','-pix_fmt','rgb24','-f','rawvideo','-threads','1','pipe:1']),np.uint8).reshape(216,384,3)
            before=pixels(1)[190:212];after=pixels(5.5)[190:212]
            self.assertGreater(int((before[:,:,0]>70).sum()),30);self.assertLess(int((after[:,:,0]>70).sum()),5)
            self.assertEqual(events[-1][0],events[-1][1])
            core.reel.run([ff,'-v','error','-xerror','-i',out,'-f','null','-'])
    def test_detect_nested_mixed_media_and_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'2026';month=root/'9 Sep 2026';videos=month/'Videos'/'trip';photos=month/'Pics'
            videos.mkdir(parents=True);photos.mkdir();(videos/'a.MOV').touch();(photos/'b.HEIC').touch()
            other=root/'8 aug 2026';other.mkdir();(other/'wrong.mp4').touch()
            found,notes=core.detect_folders('2026-09',{'mobile':str(root),'camera':str(root/'missing')})
            self.assertEqual(len(found),2)
            self.assertEqual({r['kind']:Path(r['path']) for r in found},{'video':videos,'photo':photos})
            self.assertTrue(any('Not available' in n for n in notes))
            found,_=core.detect_folders('2026-10',{'mobile':str(root)})
            self.assertFalse(found)
    def test_detect_parent_preserves_other_inputs(self):
        app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([]);window=Window()
        window.folders[1][0].setText('camera-existing')
        window.action='detect';window.detect_types={'mobile'}
        window.on_result(([dict(type='mobile',kind='video',path='phone/videos')],['detected']))
        self.assertEqual(window.folders[0][0].text(),'phone/videos')
        self.assertEqual(window.folders[1][0].text(),'camera-existing')
        self.assertTrue(window.recursive.isChecked());window.close()
    def test_export_enabled_after_folder_selection_and_scans_first(self):
        app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([]);window=Window()
        window.folders[0][0].setText('G:/example/videos')
        self.assertTrue(window.export_button.isEnabled())
        self.assertFalse(window.rename_button.isEnabled())
        with patch.object(window,'scan') as scan:
            window.export();scan.assert_called_once();self.assertTrue(window.export_after_scan)
        window.close()
    def test_ui_defaults(self):
        app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([]);window=Window()
        self.assertEqual(window.resolution.currentText(),'4K');self.assertEqual(window.seconds.value(),5)
        self.assertFalse(window.rename_button.isEnabled());self.assertFalse(window.export_button.isEnabled());window.close()

if __name__=='__main__':unittest.main()
