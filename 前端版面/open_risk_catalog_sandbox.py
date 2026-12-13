# -*- coding: utf-8 -*-
"""風控警示量能／技術指標／大戶動向目錄與門檻沙盒（不開視窗）。"""
from __future__ import print_function
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import open_risk_window as orw


class Dummy(object):
    def __init__(self):
        self.snap_by_code = {}
        self._last_px = {}
        self._px_hist = {}

    def _num_value(self, item):
        return orw.RiskApp._num_value(self, item)

    def _chg_pct(self, snap):
        return orw.RiskApp._chg_pct(self, snap)

    def _window_up_pct(self, code, px):
        return None

    def _window_dn_pct(self, code, px):
        return None


Dummy._cond_hit = orw.RiskApp._cond_hit


class TestCatalog(unittest.TestCase):
    def test_key_price_untouched(self):
        self.assertEqual(orw.CATALOG["關鍵價格"]["long"], orw.KEY_LONG)
        self.assertEqual(orw.CATALOG["關鍵價格"]["short"], orw.KEY_SHORT)

    def test_vol_both_long_short(self):
        both = [x[2] for x in orw.VOL_BOTH]
        self.assertIn("單量>=", both)
        self.assertIn("總量>=", both)
        self.assertIn("總量創N日新高", both)
        longs = [x[2] for x in orw.VOL_LONG]
        shorts = [x[2] for x in orw.VOL_SHORT]
        self.assertIn("上漲且總量>=", longs)
        self.assertIn("下跌且總量>=", shorts)
        self.assertIn("爆量上漲", longs)
        self.assertIn("爆量下跌", shorts)

    def test_indicator_mirror(self):
        self.assertEqual(len(orw.IND_LONG), 9)
        self.assertEqual(len(orw.IND_SHORT), 9)
        self.assertEqual(orw.IND_LONG[0][2], "KD低檔黃金交叉")
        self.assertEqual(orw.IND_SHORT[0][2], "KD高檔死亡交叉")

    def test_big_player_mirror(self):
        self.assertEqual(len(orw.BIG_LONG), 4)
        self.assertEqual(len(orw.BIG_SHORT), 4)
        self.assertIn("大戶流入", [x[2] for x in orw.BIG_LONG])
        self.assertIn("大戶流出", [x[2] for x in orw.BIG_SHORT])

    def test_fuzzy_skipped(self):
        for name in ("爆量上漲", "爆量下跌", "KD低檔黃金交叉", "大戶流入", "估計量放大"):
            self.assertIn(name, orw.PATTERN_SKIP)

    def test_shape_empty_until_screenshot(self):
        self.assertEqual(orw.SHAPE_LONG, orw.EMPTY)
        self.assertEqual(orw.SHAPE_SHORT, orw.EMPTY)

    def test_pair_and_volume_hit(self):
        self.assertEqual(orw._pair_nums("3|10000"), (3.0, 10000.0))
        d = Dummy()
        d.snap_by_code["2330"] = {
            "px": 100.0, "prev": 95.0, "volume": 12000.0, "last_qty": 50.0,
            "vols": [1000, 2000, 3000, 12000],
        }
        self.assertTrue(d._cond_hit({"code": "2330", "prefix": "總量>=", "value": "10000"}))
        self.assertFalse(d._cond_hit({"code": "2330", "prefix": "總量>=", "value": "20000"}))
        self.assertTrue(d._cond_hit({"code": "2330", "prefix": "單量>=", "value": "40"}))
        self.assertTrue(d._cond_hit({"code": "2330", "prefix": "上漲且總量>=", "value": "3|10000"}))
        self.assertFalse(d._cond_hit({"code": "2330", "prefix": "爆量上漲", "value": ""}))
        self.assertTrue(d._cond_hit({"code": "2330", "prefix": "總量創N日新高", "value": "4"}))
        self.assertTrue(d._cond_hit({"code": "2330", "prefix": "總量突破N日均量", "value": "3"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
