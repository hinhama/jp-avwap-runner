import datetime as dt
import unittest
from edinet_history import partition_submission_range

class SubmissionRangeTests(unittest.TestCase):
    def test_original_date_not_listing_date(self):
        rows=[{'docID':'S100WZGB','submitDateTime':'2026-03-19 09:00','docInfoEditStatus':'1'},
              {'docID':'current','submitDateTime':'2026-10-01 00:00'},
              {'docID':'last','submitDateTime':'2026-10-31 23:59'},
              {'docID':'later','submitDateTime':'2026-11-01 00:00'}]
        included,outside=partition_submission_range(rows,dt.date(2026,10,1),dt.date(2026,10,31))
        self.assertEqual([r['docID'] for r in included],['current','last'])
        self.assertEqual([r['docID'] for r in outside],['S100WZGB','later'])
        self.assertEqual(outside[0],rows[0])
    def test_missing_timestamp_fails_closed(self):
        with self.assertRaises((KeyError,ValueError,TypeError)):
            partition_submission_range([{'docID':'bad'}],dt.date(2026,10,1),dt.date(2026,10,31))
    def test_timezone_rejected(self):
        with self.assertRaises(ValueError):
            partition_submission_range([{'submitDateTime':'2026-10-01T00:00:00+09:00'}],dt.date(2026,10,1),dt.date(2026,10,31))

if __name__=='__main__': unittest.main()
