import os,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch
from PySide6 import QtWidgets,QtCore
from monthly_summary import summary_services as services,core
from monthly_summary.app import Window,configure_font

class ServicesTests(unittest.TestCase):
    def row(self,path):
        stat=path.stat()
        return dict(path=str(path),kind='photo',source='mobile',capture_local='2026-10-01T11:17:29-05:00',duration=0,size=stat.st_size,mtime_ns=stat.st_mtime_ns,proposed_name=path.name)

    def test_project_duplicate_exclusion_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);a=root/'a.jpg';b=root/'b.jpg';c=root/'c.jpg'
            a.write_bytes(b'one');b.write_bytes(b'one');c.write_bytes(b'two')
            rows=[self.row(p) for p in [a,b,c]]
            duplicates=services.find_duplicates(rows)
            self.assertEqual(duplicates,{str(b):str(a)})
            rows[1].update(included=False,duplicate_of=str(a))
            project=root/'project.json';services.save_project(project,{'resolution':'4K'},rows,[])
            loaded=services.load_project(project);self.assertEqual(loaded['rows'],rows)
            render=services.render_rows(loaded['rows']);self.assertEqual(len(render),2)
            self.assertTrue(all('included' not in row and 'duplicate_of' not in row for row in render))
            self.assertEqual(services.estimate(rows,'4K',5)['seconds'],10)
            b.write_bytes(b'changed')
            with self.assertRaises(ValueError):services.find_duplicates(rows)

    def test_timestamp_retains_explicit_offset(self):
        self.assertEqual(services.timestamp('2026-10-01T11:17:29-05:00'),'Oct 1, 2026 · 11:17 AM CDT')
        self.assertIn('11:17 AM UTC+09:00',services.timestamp('2026-10-01T11:17:29+09:00'))
        self.assertIn('local time',services.timestamp('2026-10-01T11:17:29'))

    def test_cleanup_preserves_interrupted_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);work=root/'.monthly-summary-work';work.mkdir()
            completed=work/('a'*64);completed.mkdir();(completed/'completed.json').write_text('{}');(completed/'00000.mov').write_bytes(b'abc')
            incomplete=work/('b'*64);incomplete.mkdir();(incomplete/'00000.mov').write_bytes(b'keep')
            final=root/'summary.mp4';final.write_bytes(b'final')
            self.assertEqual(len(services.completed_caches(root)),1)
            services.clear_completed(root)
            self.assertFalse((completed/'00000.mov').exists());self.assertTrue((incomplete/'00000.mov').exists());self.assertEqual(final.read_bytes(),b'final')

    def test_ui_review_and_settings(self):
        app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([]);configure_font(app)
        with patch.object(services,'load_preferences',return_value={}),patch.object(services,'save_json'):
            window=Window()
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'Screenshot.jpg';p.write_bytes(b'abc');window.rows=[self.row(p)];window.populate()
                self.assertTrue(window.export_button.isEnabled())
                window.media_model.setData(window.media_model.index(0,0),QtCore.Qt.Unchecked,QtCore.Qt.CheckStateRole)
                self.assertFalse(window.rows[0]['included']);self.assertFalse(window.export_button.isEnabled())
                window.parents['mobile'].setText(tmp);window.seconds.setValue(7)
                settings=window.settings_data();window.restore_settings(settings)
                self.assertEqual(window.seconds.value(),7);self.assertEqual(window.parents['mobile'].text(),tmp)
            window.close()

if __name__=='__main__':unittest.main()
