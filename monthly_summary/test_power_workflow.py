import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch,Mock
from monthly_summary import core,cleanup,recovery,publication,media_cache,job_control

class PowerWorkflowTests(unittest.TestCase):
    def photo(self,root):
        p=root/'2026-11-01_12-00-00.jpg';core.reel.Image.new('RGB',(64,48),'red').save(p)
        return core.scan([dict(path=str(root),type='camera',kind='photo')],'2026-11')[0]
    def test_separate_workspace_export_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);rows=self.photo(root);work=root/'ssd';output=root/'destination'/'out.mp4'
            core.export(rows,output,'small',1,False,working_dir=work)
            self.assertTrue(output.exists());self.assertFalse(list(work.glob('.monthly-summary-*')))
            self.assertFalse(list(output.parent.glob('.monthly-summary-*')))
    def test_resume_metadata_and_discard(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);rows=self.photo(root)
            with patch.object(core,'render_one',side_effect=RuntimeError('interrupted')),self.assertRaises(RuntimeError):core.export(rows,root/'out.mp4','small',1,False)
            jobs=recovery.jobs(root);self.assertEqual(len(jobs),1);self.assertFalse(jobs[0]['complete'])
            self.assertEqual(jobs[0]['request']['output'],str(root/'out.mp4'));self.assertEqual(jobs[0]['manifest']['files'],rows)
            recovery.discard(root,jobs[0]['folder']);self.assertFalse(list(root.glob('.monthly-summary-*')))
            self.assertTrue(Path(rows[0]['path']).exists())
    def test_empty_job_does_not_keep_shared_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);empty=root/'.monthly-summary-work'/('a'*64);empty.mkdir(parents=True);(empty/'export.lock').write_bytes(b'0');(empty/'request.json').write_text('{}')
            shared=root/'.monthly-summary-clips'/('b'*64);shared.mkdir(parents=True);(shared/'clip').write_bytes(b'temp')
            cleanup.clear_successful(root);self.assertFalse(list(root.glob('.monthly-summary-*')))
    def test_metadata_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(media_cache,'runtime_dir',return_value=Path(tmp)/'runtime'):
            p=Path(tmp)/'file';p.write_bytes(b'a');producer=Mock(return_value={'hello':1})
            self.assertEqual(media_cache.cached(p,{},producer),media_cache.cached(p,{},producer));self.assertEqual(producer.call_count,1)
            p.write_bytes(b'changed');media_cache.cached(p,{},producer);self.assertEqual(producer.call_count,2)
    def test_cleanup_warning_does_not_fail_finished_export(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(core.SIZES,{'small':(128,72)}),patch.object(core,'choose_encoder',return_value='libx264'):
            root=Path(tmp);rows=self.photo(root);events=[]
            with patch.object(cleanup,'clear_successful',side_effect=PermissionError('locked')):core.export(rows,root/'out.mp4','small',1,False,lambda *a:events.append(a))
            self.assertTrue((root/'out.mp4').exists());self.assertTrue(any('Cleanup warning' in e[2] for e in events))

    def test_verified_copy_and_cancel_preserve_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'source';src.write_bytes(b'content'*100);dst=root/'final.mp4'
            with patch.object(publication.job_control,'checkpoint',side_effect=job_control.Cancelled('stop')),self.assertRaises(job_control.Cancelled):publication.copy_verified(src,dst,lambda *a:None)
            self.assertTrue(src.exists());self.assertFalse(dst.exists());self.assertFalse(list(root.glob('*.partial')))
            publication.copy_verified(src,dst,lambda *a:None);self.assertEqual(dst.read_bytes(),b'content'*100);self.assertFalse(src.exists())

    def test_copy_checksum_failure_never_publishes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'source';src.write_bytes(b'content');dst=root/'final.mp4'
            a=Mock();a.digest.return_value=b'a';b=Mock();b.digest.return_value=b'b'
            with patch.object(publication.hashlib,'sha256',side_effect=[a,b]),self.assertRaisesRegex(ValueError,'checksum'):
                publication.copy_verified(src,dst,lambda *a:None)
            self.assertTrue(src.exists());self.assertFalse(dst.exists());self.assertFalse(list(root.glob('*.partial')))
    def test_table_filter_keeps_correct_selection(self):
        from PySide6 import QtCore
        from monthly_summary.media_table import MediaModel,MediaFilter
        rows=[dict(path='/a/'+n,kind='photo',source='mobile',capture_local='2026-11-01T12:00:00',proposed_name=n) for n in ['first.jpg','second.jpg']]
        model=MediaModel();model.load(rows);proxy=MediaFilter();proxy.setSourceModel(model);proxy.search_text('second')
        self.assertEqual(proxy.rowCount(),1)
        proxy.setData(proxy.index(0,0),QtCore.Qt.Unchecked,QtCore.Qt.CheckStateRole)
        self.assertTrue(rows[0].get('included',True));self.assertFalse(rows[1]['included'])
