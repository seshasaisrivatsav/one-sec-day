"""Headless regression tests for retained frames and timeline drop handling."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import copy
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt,QMimeData,QPointF
from PySide6.QtGui import QImage,QDragEnterEvent,QDropEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer,QVideoFrame
from editor import core
from editor.app import Editor,MEDIA_MIME,ImportProgress,FoldersDialog,Strip


class PlaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.temp=tempfile.TemporaryDirectory(); cls.root=Path(cls.temp.name)
        cls.clip=cls.root/'2020-02-01-12-00-00.mp4'
        core.reel.run([core.reel.tool('ffmpeg'),'-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=30',
                       '-t','4','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-y',str(cls.clip)],timeout=30)
        source=dict(path=str(cls.root),type='mobile',timezone='America/Chicago',video_clock='utc')
        cls.record=core.reel.describe(cls.clip,source)
        cls.source=source

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def wait_for(self,predicate,timeout=12):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            self.app.processEvents();time.sleep(.01)
            if predicate():return
        self.fail('Timed out waiting for editor')

    def setUp(self):
        self.window=Editor();self.window.cache=self.root/'cache'
        self.window.project=core.fresh();self.window.project.update(month='2020-02',sources=[self.source],records=[copy.deepcopy(self.record)])
        self.window.refresh_months();self.window.show()
        self.errors=[];self.window.error=self.errors.append

    def tearDown(self):
        w=self.window
        self.wait_for(lambda:not w.busy and not (w.frame_worker and w.frame_worker.isRunning()) and not (w.thumbnail_worker and w.thumbnail_worker.isRunning()))
        w.close();self.app.processEvents()

    def test_scrub_photo_and_pause_retain_visible_frame(self):
        w=self.window;w.show_record(self.record,.4)
        self.wait_for(lambda:not w.video.image.isNull() and w.frame_worker is None)
        first=w.video.image.copy()
        w.change_start(2.3)
        self.wait_for(lambda:w.frame_worker is None and not w.seek_timer.isActive() and w.video.image!=first)
        self.assertFalse(w.busy)
        w.play_file(str(self.clip),500,True)
        self.wait_for(lambda:w.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState)
        self.assertEqual(w.play_button.toolTip(),'Pause')
        w.player.pause();last=w.video.image.copy();w.receive_frame(QVideoFrame())
        self.assertEqual(w.video.image,last)
        self.assertEqual(w.play_button.toolTip(),'Play')
        from PIL import Image
        photo=self.root/'2020-02-02.jpg';Image.new('RGB',(400,250),'coral').save(photo)
        record=core.reel.describe(photo,self.source)
        w.show_record(record)
        self.wait_for(lambda:w.frame_worker is None and w.video.image!=last)
        self.assertFalse(w.busy)
        self.assertEqual(w.video.image.size().width(),960)
        self.assertEqual(self.errors,[])

    def test_drag_drop_and_remove_keep_day_slots(self):
        w=self.window;self.app.processEvents()
        item=w.timeline.item(0);point=w.timeline.visualItemRect(item).center()
        mime=QMimeData();mime.setData(MEDIA_MIME,str(self.clip).encode())
        enter=QDragEnterEvent(point,Qt.DropAction.CopyAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(w.timeline.viewport(),enter)
        self.assertTrue(enter.isAccepted())
        drop=QDropEvent(QPointF(point),Qt.DropAction.CopyAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(w.timeline.viewport(),drop)
        self.assertTrue(drop.isAccepted())
        self.assertEqual(w.project['selections']['2020-02-01']['kind'],'video')
        w.remove_clip()
        self.assertEqual(w.project['selections']['2020-02-01']['kind'],'missing')
        self.assertIn('2020-02-01',w.project['locked'])
        self.assertEqual(w.timeline.count(),29)
        self.assertEqual(self.errors,[])

    def test_import_dialog_and_duration_labels(self):
        w=self.window;w.project_path=self.root/'test-project.osd.json'
        progress=[]
        with patch.object(FoldersDialog,'exec',return_value=1),patch.object(FoldersDialog,'sources',return_value=[self.source]):
            w.import_folders()
        self.assertTrue(any(d.isVisible() for d in w.findChildren(ImportProgress)))
        w.worker.progress.connect(progress.append)
        self.wait_for(lambda:not w.busy,30)
        self.assertFalse(any(d.isVisible() for d in w.findChildren(ImportProgress)))
        self.assertTrue(any('files processed' in message for message in progress))
        self.assertTrue(any('scoring' in message for message in progress))
        labels=[s.item(i).text() for s in w.scroll.findChildren(Strip) for i in range(s.count())]
        self.assertTrue(any('0:04.0' in label for label in labels))
        self.assertEqual(self.errors,[])

    def test_rotation_saved_and_export_progress_bar(self):
        w=self.window;core.select(w.project,w.project['records'][0],1)
        w.show_record(w.project['records'][0],1);w.rotate_current(90)
        self.assertEqual(w.current['rotation'],90)
        self.assertEqual(w.project['selections']['2020-02-01']['rotation'],90)
        self.assertEqual(w.project['selections']['2020-02-01']['start_seconds'],1)
        w.rotate_current(180);self.assertEqual(w.current['rotation'],270)
        w.rotate_current(0,reset=True);self.assertEqual(w.current['rotation'],0)
        dialog=ImportProgress('Exporting',w)
        dialog.update_progress('Rendered 12 of 31 days — 2020-02-12')
        self.assertEqual(dialog.bar.value(),12);self.assertEqual(dialog.bar.maximum(),32)
        dialog.update_progress('Assembling the monthly video…');self.assertEqual(dialog.bar.value(),12)
        dialog.update_progress('Export complete');self.assertEqual(dialog.bar.value(),100)
        dialog.accept()


if __name__=='__main__':unittest.main()
