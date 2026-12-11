import csv,json,tempfile,unittest
from pathlib import Path
from publish_avwap_chunks import publish
class PublishTests(unittest.TestCase):
    def test_atomic_files_and_reject_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);src=p/"source.csv";dest=p/"data";day="2026-12-11"
            src.write_text("code,status,price_date,asof_jst\n130A,ok,2026-12-11,2026-12-11\n7203,ok,2026-12-11,2026-12-11\n")
            publish(src,dest,day,min_rows=2)
            idx=json.loads((dest/"avwap_index.json").read_text())
            self.assertEqual(idx["total_rows"],2)
            self.assertEqual(set(idx["chunks"]),{"13","72"})
            self.assertEqual((dest/"avwap_market_latest.csv").read_bytes(),src.read_bytes())
            self.assertEqual(len(json.loads((dest/"avwap_publication.json").read_text())["chunk_sha256"]),2)
            for key in idx["chunks"]:
                with (dest/"chunks"/(key+".csv")).open() as f:self.assertEqual(len(list(csv.DictReader(f))),1)
            with self.assertRaises(ValueError):publish(src,dest,"2026-12-10",min_rows=2)
            src.write_text("code,status,price_date,asof_jst\n130A,ok,2026-12-10,2026-12-11\n7203,ok,2026-12-11,2026-12-11\n")
            with self.assertRaisesRegex(ValueError,"coverage"):publish(src,dest,day,min_rows=2)
            self.assertEqual(json.loads((dest/"avwap_index.json").read_text()),idx)
if __name__=="__main__":unittest.main()
