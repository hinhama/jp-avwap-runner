from pathlib import Path
import json
import unittest
from ep_inaba_research import cases

class InabaTest(unittest.TestCase):
    def test_bounds_do_not_look_like_exact_debt(self):
        rules=json.loads(Path("ep_hunter_rules_v1.json").read_text())
        t={"archived":{"current_interim_debt_yen":244_000_000},
           "cases":{"march_only":{"ep_yen":17_485_723_398,"ep_ev":0.07847,"ep_yoy":0.3752,"stress_ep_yen":14_985_697_863}}}
        b=cases(13_628_450_000,t,rules)
        x,y,z=b["cases"].values()
        for key in ("forecast_ep_yen","ttm_ep_yen","ttm_ep_ev"):
            self.assertGreater(x[key],y[key])
            self.assertGreater(y[key],z[key])
        self.assertGreater(b["forecast_ep_growth_debt_ceiling_yen"],y["assumed_interim_debt_yen"])
        self.assertLess(b["forecast_ep_growth_debt_ceiling_yen"],z["assumed_interim_debt_yen"])
        self.assertTrue(z["ttm_numeric_pass"])
        self.assertFalse(z["forecast_numeric_pass"])
