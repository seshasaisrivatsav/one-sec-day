import tempfile,unittest
from pathlib import Path
from monthly_summary import organizer
from monthly_summary.core import reel

class OrganizerTests(unittest.TestCase):
    def photo(self,path):path.parent.mkdir(parents=True,exist_ok=True);reel.Image.new('RGB',(30,30),'blue').save(path)
    def test_reuse_month_alias_and_collision_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            year=Path(tmp)/'2026';dump=year/'Dump';src=dump/'nested'/'2026-03-04_12-00-00.jpg';self.photo(src)
            existing=year/'3 mAR 2026'/'Pics'/src.name;self.photo(existing);before=existing.read_bytes()
            plan=organizer.plan(dump);self.assertEqual(len(plan['rows']),1);self.assertIn('_1.jpg',plan['rows'][0]['destination'])
            self.assertTrue(src.exists());result=organizer.move(plan,Path(tmp)/'journal.jsonl')
            self.assertEqual(result['completed'],1);self.assertFalse(src.exists());self.assertEqual(existing.read_bytes(),before)
            self.assertTrue(Path(plan['rows'][0]['destination']).exists())
            self.assertFalse(organizer.plan(dump)['rows'])
    def test_unknown_wrong_year_and_missing_month(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump=Path(tmp)/'2026'/'Dump'
            for name in ['unknown.jpg','2025-01-01_12-00-00.jpg','2026-12-01_12-00-00.jpg']:self.photo(dump/name)
            plan=organizer.plan(dump);self.assertEqual(len(plan['rows']),1);self.assertEqual(len(plan['issues']),2)
            self.assertEqual(Path(plan['rows'][0]['destination']).parent,dump.parent/'12 Dec 2026'/'Photos')
    def test_changed_file_prevents_all_moves(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump=Path(tmp)/'2026'/'Dump'
            for day in [1,2]:self.photo(dump/f'2026-01-0{day}_12-00-00.jpg')
            plan=organizer.plan(dump);Path(plan['rows'][-1]['source']).write_bytes(b'changed')
            with self.assertRaises(ValueError):organizer.move(plan,Path(tmp)/'journal.jsonl')
            self.assertTrue(all(Path(r['source']).exists() for r in plan['rows']))
    def test_path_escape_and_new_collision_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump=Path(tmp)/'2026'/'Dump';self.photo(dump/'2026-01-01_12-00-00.jpg');plan=organizer.plan(dump)
            plan['rows'][0]['destination']=str(Path(tmp)/'outside.jpg')
            with self.assertRaises(ValueError):organizer.move(plan,Path(tmp)/'journal.jsonl')
            plan=organizer.plan(dump);self.photo(Path(plan['rows'][0]['destination']))
            with self.assertRaises(ValueError):organizer.move(plan,Path(tmp)/'journal.jsonl')
    def test_ambiguous_month_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump=Path(tmp)/'2026'/'Dump';self.photo(dump/'2026-01-01_12-00-00.jpg')
            (dump.parent/'1 Jan 2026').mkdir();(dump.parent/'1 January 2026').mkdir()
            plan=organizer.plan(dump);self.assertFalse(plan['rows']);self.assertIn('Multiple',plan['issues'][0]['reason'])

if __name__=='__main__':unittest.main()
