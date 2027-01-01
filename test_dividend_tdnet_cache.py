import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dividend_tdnet_candidates import (cache_records, select_record, migrate_excerpt_cache,
    LEGACY_DIVIDEND_FINGERPRINT, PREVIOUS_CACHE_FINGERPRINT, historical_cache, read_historical_cache, document_key)
from datetime import date

class CacheTests(unittest.TestCase):
    def test_legacy_preservation_and_excerpt_replay(self):
        row=dict(code='1383',disclosure_date='2026-12-15',source_url='https://example.invalid',pdf_sha256='a'*64)
        old=dict(forecast_total_dps=None,prior_total_dps=None,verified=False,quality='CANDIDATE_ONLY')
        record={**row,'verified':False,'quality':'CANDIDATE_ONLY','status':'candidate','total_dps_candidates':[old],'policy_candidates':[],'component_candidates':[]}
        header='2.配当の状況\n年間配当金 配当金総額 配当性向 純資産配当率\n第1四半期末 第2四半期末 第3四半期末 期末 合計\n'
        excerpt=header+'2026年10月期 - 0.00 - 10.00 10.00 16 8.7 0.7\n2027年10月期(予想) - 0.00 - 10.00 10.00 12.8'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            idx=dict(extractor_fingerprint=LEGACY_DIVIDEND_FINGERPRINT,coverage='FULL_ELIGIBLE_ATTEMPT',quality='CANDIDATE_ONLY',attempted=1)
            (root/'index.json').write_text(json.dumps(idx))
            (root/'by_code.json').write_text(json.dumps({'1383':[record]}))
            (root/'candidates.json').write_text(json.dumps([{**record,'pages':[{'page':1,'text':excerpt}]}]))
            cache=cache_records(root,'new')
            self.assertEqual(len(cache),1)
            replay=migrate_excerpt_cache(root,cache,'new')
            self.assertEqual(len(replay),1)
            with patch('dividend_tdnet_candidates.collect',side_effect=AssertionError('must not fetch')):
                new=select_record(row,cache,replay,'new')
                self.assertEqual(new['total_dps_candidates'][0]['forecast_total_dps'],10)
                self.assertFalse(new['verified'])
                self.assertEqual(new['acquisition'],'replayed_exact_excerpt')
            with patch('dividend_tdnet_candidates.collect',return_value={'status':'unavailable'}):
                retained=select_record(row,cache,{},'new')
                self.assertEqual(retained['acquisition'],'retained_exact_hash_after_unavailable')
                self.assertEqual(retained['total_dps_candidates'],[old])
            idx['extractor_fingerprint']='unknown'
            (root/'index.json').write_text(json.dumps(idx))
            self.assertEqual(cache_records(root,'new'),{})

    def test_absent_exact_evidence_preserved_but_not_current(self):
        def record(code,day,sha):
            return dict(code=code,disclosure_date=day,source_url='https://example.invalid/'+code,
                        pdf_sha256=sha*64,verified=False,quality='CANDIDATE_ONLY',status='candidate',
                        total_dps_candidates=[{'forecast_total_dps':10}],policy_candidates=[],component_candidates=[],
                        source_extractor_fingerprint=PREVIOUS_CACHE_FINGERPRINT)
        old=record('1301','2026-11-06','a')
        current=record('1302','2026-12-29','b')
        expired=record('1303','2026-07-01','c')
        src={document_key(r):r for r in [old,current,expired]}
        hist=historical_cache(src,{document_key(current)},date(2027,1,1),'new')
        self.assertEqual(hist['count'],1)
        self.assertEqual(hist['records'],[old])
        self.assertIsNone(hist['official_pass_count'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'historical_cache.json'
            path.write_text(json.dumps(hist))
            loaded=read_historical_cache(path,'new')
            with patch('dividend_tdnet_candidates.collect',side_effect=AssertionError('same hash must not refetch')):
                self.assertEqual(select_record(old,loaded,{},'new')['acquisition'],'reused_exact_hash')
            with patch('dividend_tdnet_candidates.collect',return_value={'status':'unavailable'}) as f:
                changed={**old,'pdf_sha256':'d'*64}
                self.assertEqual(select_record(changed,loaded,{},'new')['status'],'unavailable')
                f.assert_called_once_with(changed)
            hist['records']=[old,old]
            hist['count']=2
            path.write_text(json.dumps(hist))
            with self.assertRaises(ValueError): read_historical_cache(path,'new')
