import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import run_archive_batch as batch
import daily_reel as r
from screen_recording import prefer_non_screen


class ArchiveBatchTests(unittest.TestCase):
    def test_flat_publish_preserves_previous(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);out=root/'movies';out.mkdir();work=root/'support'
            old=out/'2020_02.mp4';old.write_bytes(b'old verified movie')
            movie=root/'new.mp4';movie.write_bytes(b'new verified movie')
            with patch.object(batch,'verify_movie',return_value={'fps':30}):batch.publish(movie,'2020-02',out,work)
            self.assertEqual([p.name for p in out.iterdir()],['2020_02.mp4'])
            self.assertEqual(old.read_bytes(),b'new verified movie')
            self.assertEqual(next((work/'previous-videos').iterdir()).read_bytes(),b'old verified movie')

    def test_screen_recording_loses_across_sources(self):
        suspect=dict(kind='video',source='mobile',duration=5,screen_recording_reason='screen',capture_local='2026-09-01',path='a')
        real=dict(suspect,source='camera',screen_recording_reason='',path='b')
        candidates=prefer_non_screen([suspect,real])
        self.assertEqual(sorted(candidates,key=lambda rec:r.rank(rec,{'priority':'mobile-first'}))[0],real)

    def test_resolution_check_rejects_1080(self):
        with patch.object(r,'probe',return_value=dict(streams=[dict(codec_type='video',width=1920,height=1080,avg_frame_rate='30/1')])):
            with self.assertRaises(ValueError):batch.verify_movie('unused','2020-02')


if __name__=='__main__':unittest.main()
