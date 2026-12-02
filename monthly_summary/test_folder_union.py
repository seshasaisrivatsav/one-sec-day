import os,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch
from PySide6 import QtWidgets
from monthly_summary import core,summary_services
from monthly_summary.app import Window

class FolderUnionTests(unittest.TestCase):
    def test_recursive_union_ignores_companions_and_uses_filename_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);phone=root/'phone';camera=root/'camera'
            paths=[phone/'Pics'/'2026-10-01_12-00-00.jpg',camera/'Videos'/'2026-10-02_12-00-00.mp4',phone/'Videos'/'2026-10-03_12-00-00.mp4']
            for p in paths:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'media')
            paths[0].with_name('._'+paths[0].name).write_bytes(b'AppleDouble')
            sources=[dict(path=str(phone),type='mobile',kind='auto'),dict(path=str(camera),type='camera',kind='auto')]
            def describe(p,source,*args):
                self.assertFalse(p.name.startswith('._'))
                return dict(path=str(p),kind='photo' if p.suffix=='.jpg' else 'video',source=source,capture_local='2026-11-01T12:00:00',duration=1)
            with patch('monthly_summary.metadata.describe',side_effect=describe):
                rows,issues=core.scan(sources,'',True,filename_dates=True,ordering='chronological')
                self.assertFalse(issues);self.assertEqual([r['path'] for r in rows],[str(p) for p in paths])
                self.assertTrue(all(r['capture_local'].startswith('2026-10') for r in rows))
                filtered,notes=core.scan(sources,'2026-11',True,filename_dates=True,ordering='chronological')
                self.assertFalse(filtered);self.assertIn('2026-10',notes[0]['reason'])

    def test_old_preferences_do_not_silently_filter_month(self):
        app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with patch.object(summary_services,'load_preferences',return_value={'month':'2026-11'}),patch.object(summary_services,'save_json'):
            w=Window();w.parents['camera'].setText('G:/CAMERA_UPLOADS/2026/10 Oct 2026')
            self.assertFalse(w.filter_month.isChecked())
            with patch.object(w,'start') as start,patch.object(core,'scan',return_value=([],[])) as scan:
                w.scan();start.call_args.args[1](lambda *a:None)
                self.assertEqual(scan.call_args.args[1],'');self.assertTrue(scan.call_args.kwargs['filename_dates']);self.assertEqual(scan.call_args.kwargs['ordering'],'chronological')
            w.close()

if __name__=='__main__':unittest.main()
