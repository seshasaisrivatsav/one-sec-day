import subprocess,tempfile,threading,time,unittest
from pathlib import Path
from monthly_summary import core,job_control

class ControlsTests(unittest.TestCase):
    def test_pause_resume_and_stop_checkpoint(self):
        c=job_control.Control();c.pause();events=[]
        def task():
            try:c.checkpoint();events.append('resumed')
            except job_control.Cancelled:events.append('stopped')
        t=threading.Thread(target=task);t.start();time.sleep(.05);self.assertFalse(events)
        c.resume();t.join(1);self.assertEqual(events,['resumed'])
        c.pause();t=threading.Thread(target=task);t.start();c.stop();t.join(1);self.assertEqual(events[-1],'stopped')
    def test_pause_and_stop_active_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=job_control.Control();outcomes=[];progress=[]
            def render():
                try:
                    with job_control.active(c):
                        core.run_ffmpeg(['-re','-f','lavfi','-i','testsrc2=s=128x72:r=30','-t','20','-f','null','-'],Path(tmp),20,progress.append)
                except job_control.Cancelled:outcomes.append('stopped')
            thread=threading.Thread(target=render);thread.start()
            deadline=time.monotonic()+8
            while not progress and time.monotonic()<deadline:time.sleep(.05)
            self.assertTrue(progress);process=c.process;c.pause();time.sleep(.15);count=len(progress);time.sleep(.25)
            self.assertEqual(count,len(progress));self.assertIsNone(process.poll())
            c.resume();time.sleep(.6);self.assertGreater(len(progress),count)
            c.pause();c.stop();thread.join(5)
            self.assertFalse(thread.is_alive());self.assertEqual(outcomes,['stopped']);self.assertIsNotNone(process.poll())
    def test_wrong_folder_roles_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'MOBILE_UPLOADS'/'Videos';root.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError,'Phone'):
                core.scan([dict(path=str(root),type='camera',kind='video')],'2026-10')
            with self.assertRaisesRegex(ValueError,'video'):
                core.scan([dict(path=str(root),type='mobile',kind='photo')],'2026-10')

if __name__=='__main__':unittest.main()
