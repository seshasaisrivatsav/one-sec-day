import tempfile,unittest,threading,time
from pathlib import Path
from unittest.mock import patch,Mock
from monthly_summary import core,pipeline,job_control

class PipelineTests(unittest.TestCase):
    def test_bad_photo_skip_is_explicit_and_reports_path(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);rows=self.photos(root)
            bad=root/'broken.jpg';bad.write_bytes(b'not an image');s=bad.stat()
            rows.append(dict(rows[0],path=str(bad),size=s.st_size,mtime_ns=s.st_mtime_ns))
            with self.assertRaisesRegex(ValueError,'broken.jpg'),patch.object(core,'render_one',side_effect=AssertionError('Preflight must block before render')):core.export(rows,root/'strict.mp4','small',1,False)
            events=[];core.export(rows,root/'continued.mp4','small',1,False,lambda *a:events.append(a),skip_bad_photos=True,cleanup_on_success=False)
            self.assertEqual(core.reel.video_stream(core.reel.probe(root/'continued.mp4'))['nb_frames'],'60')
            self.assertTrue(any('SKIPPED unreadable photo:' in e[2] for e in events))
            self.assertTrue(list((root/'.monthly-summary-work').glob('*/skipped-photos.json')))
    def test_preflight_duplicate_selection_and_space_gate(self):
        from monthly_summary import preflight
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}):
            root=Path(tmp);rows=self.photos(root);work=root/'job';work.mkdir()
            self.assertEqual(preflight.check(rows+rows,root/'out.mp4','small',1,False,'libx264',work,lambda *a:None),{})
            disk=Mock(free=101*1024**2)
            with patch.object(preflight.shutil,'disk_usage',return_value=disk),self.assertRaisesRegex(ValueError,'estimated additional space'):
                preflight.check(rows,root/'out.mp4','small',30,False,'libx264',work,lambda *a:None)

    def test_preflight_bad_video_blocks_before_render(self):
        from monthly_summary import preflight
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);rows=self.photos(root);rows[0]['kind']='video';rows[0]['duration']=1
            with patch.object(core.reel,'probe',return_value={'streams':[{'codec_type':'video','index':0}]}),patch.object(core,'run_ffmpeg',side_effect=RuntimeError('corrupt stream')),patch.object(core,'render_one',side_effect=AssertionError('Must not render')),self.assertRaisesRegex(ValueError,'corrupt stream'):
                core.export(rows,root/'out.mp4','small',1,False)

    def photos(self,root):
        for i,color in enumerate(['red','blue']):core.reel.Image.new('RGB',(64,48),color).save(root/f'2026-10-01_12-00-0{i}.jpg')
        return core.scan([dict(path=str(root),type='camera',kind='photo')],'2026-10')[0]
    def test_reorder_reuses_clips_and_duration_reuses_photo(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);rows=self.photos(root)
            core.export(rows,root/'first.mp4','small',1,False,cleanup_on_success=False)
            with patch.object(core,'render_one',side_effect=AssertionError('Must reuse')):
                core.export(list(reversed(rows)),root/'reverse.mp4','small',1,False,cleanup_on_success=False)
            with patch.object(core.reel,'open_photo',side_effect=AssertionError('Prepared photo must be reused')):
                core.export(rows,root/'longer.mp4','small',2,False)
            self.assertEqual(core.reel.video_stream(core.reel.probe(root/'longer.mp4'))['nb_frames'],'120')
    def test_parallel_is_bounded_and_duration_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);rows=self.photos(root);rows=rows+rows
            work=root/'job';work.mkdir();active=0;peak=0;guard=threading.Lock();events=[]
            def render(row,size,seconds,zoom,progress,folder,encoder):
                nonlocal active,peak
                with guard:active+=1;peak=max(peak,active)
                time.sleep(.1);(folder/'00000.mov').write_bytes(b'segment');progress(.5,2,'half')
                with guard:active-=1
            with patch.object(core,'render_one',side_effect=render),patch.object(core,'valid_segment',return_value=True):
                segments,counts=pipeline.render_segments(rows,root/'out.mp4','1080p',1,False,lambda *a:events.append(a),work,'h264_nvenc')
            self.assertEqual(peak,2);self.assertEqual(len(segments),4)
            self.assertEqual(events[-1][0],4);self.assertEqual(events[-1][1],4)
            self.assertEqual([e[0] for e in events],sorted(e[0] for e in events))
    def test_control_handles_multiple_processes(self):
        c=job_control.Control();a=Mock();b=Mock();a.poll.return_value=None;b.poll.return_value=None
        c.attach(a);c.attach(b)
        with patch.object(c,'_suspend') as suspend:
            c.pause();self.assertEqual(suspend.call_count,2)
            c.resume();self.assertEqual(suspend.call_count,4)
        c.stop();a.kill.assert_called_once();b.kill.assert_called_once();c.detach(a);self.assertIn(b,c.processes)

    def test_stop_terminates_both_real_renderers(self):
        with tempfile.TemporaryDirectory() as tmp:
            control=job_control.Control();outcomes=[];threads=[]
            def run(index):
                folder=Path(tmp)/str(index);folder.mkdir()
                try:
                    with job_control.active(control):core.run_ffmpeg(['-re','-f','lavfi','-i','color=s=64x64:r=30','-t','20','-f','null','-'],folder,20,lambda *a:None)
                except job_control.Cancelled:outcomes.append(index)
            for i in range(2):
                t=threading.Thread(target=run,args=(i,));threads.append(t);t.start()
            deadline=time.monotonic()+5
            while len(control.processes)<2 and time.monotonic()<deadline:time.sleep(.02)
            self.assertEqual(len(control.processes),2)
            control.pause();control.resume();control.stop()
            for t in threads:t.join(5);self.assertFalse(t.is_alive())
            self.assertEqual(sorted(outcomes),[0,1])

if __name__=='__main__':unittest.main()
