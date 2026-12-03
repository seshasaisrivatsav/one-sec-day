import unittest,tempfile,sys,subprocess,threading,time
from pathlib import Path
from unittest.mock import Mock,patch
from monthly_summary import core,chapters,preview,watchdog,job_control

class PreviewChapterTests(unittest.TestCase):
    def row(self,day,kind='video',duration=60):return dict(capture_local=f'2026-11-{day:02}T12:00:00',kind=kind,duration=duration)
    def test_weeks_use_exact_timeline_counts(self):
        rows=[self.row(d) for d in [1,8,15,22,29]];report=chapters.build(rows,[1800]*5)
        self.assertEqual([c['timestamp'] for c in report['chapters']],['00:00','01:00','02:00','03:00','04:00'])
        self.assertEqual([c['title'] for c in report['chapters']],[f'Week {i}' for i in range(1,6)]);self.assertFalse(report['warnings'])
    def test_photos_at_end_repeated_weeks_and_short_notice(self):
        report=chapters.build([self.row(1),self.row(8),self.row(1,'photo')],[1800,1800,30])
        self.assertEqual(report['chapters'][-1]['title'],'Week 1 (photos continued)')
        self.assertEqual(report['chapters'][-1]['timestamp'],'02:00');self.assertTrue(report['warnings'])
    def test_missing_week_multimonth_and_fractional_frames(self):
        rows=[self.row(15),dict(self.row(1),capture_local='2026-12-01T12:00:00')]
        report=chapters.build(rows,[1801,3600])
        self.assertEqual(report['chapters'][0]['title'],'2026-11 Week 3')
        self.assertEqual(report['chapters'][1]['start_frame'],1801)
        self.assertEqual(chapters.timestamp(3661),'1:01:01')
    def test_preview_does_not_modify_month_rows(self):
        rows=[self.row(1,duration=120),self.row(2,'photo',0)]
        result=preview.sample(rows);self.assertEqual(result[0]['duration'],5);self.assertEqual(rows[0]['duration'],120)
        with self.assertRaises(ValueError):preview.sample(rows*6)
    def test_export_sidecar_uses_rendered_frames(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp)
            for d in [1,8,15]:core.reel.Image.new('RGB',(64,48),'blue').save(root/f'2026-11-{d:02}_12-00-00.jpg')
            rows=core.scan([dict(path=str(root),type='camera',kind='photo')],'2026-11')[0]
            core.export(rows,root/'out.mp4','small',1,False)
            self.assertEqual((root/'out.chapters.txt').read_text(),'00:00 Week 1\n00:01 Week 2\n00:02 Week 3\n')
            core.export(rows[:1],root/'preview.mp4','small',1,False,generate_chapters=False)
            self.assertFalse((root/'preview.chapters.txt').exists())
    def test_watchdog_stops_silent_process(self):
        proc=subprocess.Popen([sys.executable,'-c','import time; time.sleep(10)'],stdout=subprocess.PIPE,text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));diagnose=Mock()
        try:
            with self.assertRaises(watchdog.StalledError):list(watchdog.lines(proc,None,None,.15,diagnose))
            diagnose.assert_called_once();self.assertIsNotNone(proc.poll())
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdout.close()
    def test_watchdog_pause_is_not_stall(self):
        c=job_control.Control();proc=subprocess.Popen([sys.executable,'-u','-c',"import time; print('frame=1'); time.sleep(.3); print('frame=2')"],stdout=subprocess.PIPE,text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));c.attach(proc);c.pause()
        timer=threading.Timer(1.2,c.resume);timer.start()
        try:
            lines=list(watchdog.lines(proc,c,None,1,Mock()));self.assertTrue(any('frame=2' in line for line in lines))
        finally:
            timer.join();c.detach(proc)
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdout.close()

    def test_preview_ui_uses_highlighted_row_without_mutation(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6 import QtWidgets,QtCore
        from monthly_summary.app import Window
        from monthly_summary import summary_services as services
        app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with patch.object(services,'load_preferences',return_value={}),patch.object(services,'save_json'):
            window=Window()
            window.rows=[dict(self.row(i+1),path=f'/source/{i}.mp4',source='mobile',proposed_name=f'{i}.mp4') for i in range(3)];window.populate()
            window.table.selectionModel().select(window.media_filter.index(1,0),QtCore.QItemSelectionModel.Select|QtCore.QItemSelectionModel.Rows)
            with patch.object(QtWidgets.QMessageBox,'question',return_value=QtWidgets.QMessageBox.Yes),patch.object(QtWidgets.QFileDialog,'getSaveFileName',return_value=('preview.mp4','')),patch.object(window,'start') as start:
                window.preview_export();self.assertEqual(start.call_args.args[0],'preview')
                with patch.object(core,'export') as export:start.call_args.args[1](lambda *a:None)
                self.assertEqual(len(export.call_args.args[0]),1);self.assertEqual(export.call_args.args[0][0]['path'],'/source/1.mp4')
                self.assertEqual(export.call_args.args[0][0]['duration'],5);self.assertFalse(export.call_args.kwargs['generate_chapters'])
            self.assertEqual(window.rows[1]['duration'],60);window.close()

    def test_real_video_preview_is_five_seconds(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);source=root/'2026-11-01_12-00-00.mp4'
            core.reel.run([core.reel.tool('ffmpeg'),'-v','error','-f','lavfi','-i','testsrc2=s=128x72:r=30','-t','8','-c:v','libx264','-preset','ultrafast',source],timeout=30)
            rows=core.scan([dict(path=str(root),type='camera',kind='video')],'2026-11',filename_dates=True)[0]
            self.assertEqual(len(rows),1);self.assertGreater(rows[0]['duration'],5)
            core.export(preview.sample(rows),root/'preview.mp4','small',1,False,generate_chapters=False)
            stream=core.reel.video_stream(core.reel.probe(root/'preview.mp4'));self.assertEqual(int(stream['nb_frames']),150)
    def test_watchdog_allows_slow_advancing_process(self):
        script="import time;\nfor i in range(5):\n print('frame='+str(i),flush=True);time.sleep(.2)"
        proc=subprocess.Popen([sys.executable,'-u','-c',script],stdout=subprocess.PIPE,text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));diagnose=Mock()
        try:
            result=list(watchdog.lines(proc,None,None,.5,diagnose));self.assertEqual(len(result),5);diagnose.assert_not_called()
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdout.close()
