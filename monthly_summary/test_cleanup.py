import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from monthly_summary import core,cleanup

class CleanupTests(unittest.TestCase):
    def fixture(self,root):
        output=root/'movie.mp4';output.write_bytes(b'final')
        job=root/'.monthly-summary-work'/('a'*64);job.mkdir(parents=True)
        (job/'completed.json').write_text(json.dumps(dict(output=str(output),bytes=5)))
        (job/'preflight.json').write_text('{}');(job/'00000.mov').write_bytes(b'clip')
        for name in ('.monthly-summary-clips','.monthly-summary-photos'):
            child=root/name/('b'*64);child.mkdir(parents=True);(child/'cache').write_bytes(b'data')
        return job,output
    def test_success_removes_roots_preserves_output_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);job,output=self.fixture(root)
            with patch.object(cleanup,'runtime_dir',return_value=root/'app'):
                with cleanup.output_lock(root):cleanup.clear_successful(root)
            self.assertEqual(output.read_bytes(),b'final')
            self.assertFalse(list(root.glob('.monthly-summary-*')))
            self.assertTrue((root/'app/export-reports'/job.name/'preflight.json').exists())
    def test_incomplete_preserves_shared_caches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);job,_=self.fixture(root)
            incomplete=job.parent/('c'*64);incomplete.mkdir();(incomplete/'partial.mov').write_bytes(b'keep')
            with patch.object(cleanup,'runtime_dir',return_value=root/'app'):result=cleanup.clear_successful(root)
            self.assertTrue(result['interrupted_jobs_preserved']);self.assertTrue((incomplete/'partial.mov').exists())
            self.assertTrue((root/'.monthly-summary-clips').exists())
    def test_active_cache_or_unknown_path_prevents_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);job,output=self.fixture(root)
            with core.export_lock(job),self.assertRaises(RuntimeError):cleanup.clear_successful(root)
            self.assertTrue((job/'00000.mov').exists())
            unknown=root/'.monthly-summary-photos'/'not-a-cache';unknown.mkdir()
            with self.assertRaises(ValueError):cleanup.clear_successful(root)
            self.assertTrue(output.exists());self.assertTrue((job/'00000.mov').exists())
    def test_export_cleans_by_default(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);photo=root/'2026-11-01_12-00-00.jpg';core.reel.Image.new('RGB',(64,48),'red').save(photo)
            rows=core.scan([dict(path=str(root),type='camera',kind='photo')],'2026-11')[0]
            core.export(rows,root/'movie.mp4','small',1,False)
            self.assertTrue(photo.exists());self.assertTrue((root/'movie.mp4').exists())
            self.assertFalse(list(root.glob('.monthly-summary-*')))

    def test_rejected_export_creates_no_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'existing.mp4';out.write_bytes(b'keep')
            with self.assertRaises(ValueError):core.export([{}],out)
            self.assertFalse(list(root.glob('.monthly-summary-*')))
