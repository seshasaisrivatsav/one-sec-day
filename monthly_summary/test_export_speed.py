import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from monthly_summary import core

class ExportSpeedTests(unittest.TestCase):
    def test_cropped_caption_reconstructs_original(self):
        from PIL import ImageChops
        original=core.reel.caption_layer('Oct 1, 2026 · 11:17 AM CDT',1920,1080)
        cropped,x,y=core.caption_image('Oct 1, 2026 · 11:17 AM CDT',1920,1080)
        restored=core.reel.Image.new('RGBA',original.size);restored.paste(cropped,(x,y))
        self.assertIsNone(ImageChops.difference(original,restored).getbbox())
        self.assertLess(cropped.width*cropped.height,1920*1080//4)
        self.assertEqual((x%2,y%2),(0,0))

    def test_decoder_failure_keeps_gpu_encoder_before_cpu_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video=root/'2026-09-01_12-00-00.mp4'
            core.reel.run([core.reel.tool('ffmpeg'),'-v','error','-f','lavfi','-i','color=s=320x180:r=30','-t','1','-c:v','libx264','-pix_fmt','yuv420p',str(video)])
            rows,_=core.scan([dict(path=tmp,type='camera',kind='video')],'2026-09')
            calls=[];real=core.run_ffmpeg
            def render(args,*rest):
                calls.append(list(args))
                if '-hwaccel' in args:raise RuntimeError('Simulated unsupported decoder')
                if 'h264_nvenc' in args:raise RuntimeError('Simulated unavailable encoder')
                return real(args,*rest)
            with patch.dict(core.SIZES,{'small':(320,180)}),patch.object(core,'choose_encoder',return_value='h264_nvenc'),patch.object(core,'run_ffmpeg',side_effect=render):
                core.export(rows,root/'out.mp4','small',1,False)
            calls=[a for a in calls if '-filter_complex' in a]
            self.assertIn('-hwaccel',calls[0])
            software_gpu=next(i for i,a in enumerate(calls) if '-hwaccel' not in a and 'h264_nvenc' in a)
            cpu=next(i for i,a in enumerate(calls) if 'libx264' in a)
            self.assertLess(software_gpu,cpu)
            self.assertEqual(core.reel.video_stream(core.reel.probe(root/'out.mp4'))['nb_frames'],'30')
    def test_probe_falls_back(self):
        with patch.object(core.reel,'run',side_effect=RuntimeError('no GPU')) as run:
            self.assertEqual(core.choose_encoder('4K'),'libx264');self.assertEqual(run.call_count,2)
        with patch.object(core.reel,'run') as run:
            self.assertEqual(core.choose_encoder('4K','cpu'),'libx264');run.assert_not_called()
    def test_retry_reuses_completed_segment_and_cpu_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);photo=root/'2026-09-01_12-00-00.jpg';core.reel.Image.new('RGB',(320,180),'red').save(photo)
            rows,_=core.scan([dict(path=tmp,type='camera',kind='photo')],'2026-09');real=core.run_ffmpeg;failed=[False]
            def fail_gpu_and_join(args,*rest):
                if 'h264_nvenc' in args:raise RuntimeError('GPU unavailable during encoding')
                if 'concat' in args and not failed[0]:failed[0]=True;raise RuntimeError('simulated interruption at join')
                return real(args,*rest)
            with patch.dict(core.SIZES,{'small':(320,180)}),patch.object(core,'choose_encoder',return_value='h264_nvenc'):
                with patch.object(core,'run_ffmpeg',side_effect=fail_gpu_and_join):
                    with self.assertRaisesRegex(RuntimeError,'simulated interruption'):
                        core.export(rows,root/'out.mp4','small',1,False)
                segments=list((root/'.monthly-summary-work').glob('*/00000.mov'));self.assertEqual(len(segments),1);mtime=segments[0].stat().st_mtime_ns
                events=[]
                with patch.object(core,'run_ffmpeg',wraps=real) as calls:
                    core.export(rows,root/'out.mp4','small',1,False,lambda *a:events.append(a),cleanup_on_success=False)
                    self.assertEqual(calls.call_count,1);self.assertIn('concat',calls.call_args.args[0])
                self.assertEqual(mtime,segments[0].stat().st_mtime_ns)
                self.assertTrue(any('Reusing' in e[2] for e in events))
                # A caption change invalidates the cache and must render again.
                rows[0]['capture_local']='2026-09-01T12:00:01'
                with patch.object(core,'choose_encoder',return_value='libx264'),patch.object(core,'run_ffmpeg',wraps=real) as calls:
                    core.export(rows,root/'changed.mp4','small',1,False);self.assertEqual(calls.call_count,2)
    def test_lock_released_after_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                with core.export_lock(Path(tmp)):raise RuntimeError('interrupted')
            with core.export_lock(Path(tmp)):pass

if __name__=='__main__':unittest.main()
