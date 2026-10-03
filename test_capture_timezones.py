import unittest
from datetime import datetime
import daily_reel as r
from capture_timezones import localize_container,validate_rules


class TravelTimezones(unittest.TestCase):
    def source(self):
        return dict(timezone='America/Chicago',video_clock='utc',timezone_rules=[dict(
            start_utc='2005-01-01T00:00:00Z',end_utc='2015-12-21T00:00:00Z',timezone='Asia/Kolkata')])

    def test_india_day_and_half_hour_offset(self):
        value,zone=localize_container(datetime.fromisoformat('2013-03-04T20:00:00+00:00'),self.source())
        self.assertEqual(value.isoformat(),'2013-03-05T01:30:00+05:30')
        self.assertEqual(zone,'Asia/Kolkata')

    def test_embedded_local_offset_is_not_overridden(self):
        info=dict(format=dict(tags={'com.apple.quicktime.creationdate':'2013-03-05T10:00:00+05:30'}))
        self.assertEqual(r.video_date(info,self.source(),'sample.mp4')[0],'2013-03-05T10:00:00+05:30')

    def test_camera_local_clock_is_preserved(self):
        source=self.source();source['video_clock']='local'
        info=dict(format=dict(tags={'creation_time':'2013-03-05T10:00:00Z'}))
        self.assertEqual(r.video_date(info,source,'sample.mp4')[0],'2013-03-05T10:00:00')

    def test_invalid_and_overlapping_intervals_rejected(self):
        source=self.source();source['timezone_rules']*=2
        with self.assertRaises(ValueError):validate_rules(source)


if __name__=='__main__':unittest.main()
