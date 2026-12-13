# -*- coding: utf-8 -*-
"""
學員自訂選股策略範例模板。
示範如何繼承 BaseStrategy 並撰寫自己的篩選條件（此處僅示範收盤價站上 5 日均線）。
"""
import os
import sys

TEMPLATE_DIR = os.path.dirname(os.path.abspath(__file__))
STRAT_DIR = os.path.dirname(TEMPLATE_DIR)
if STRAT_DIR not in sys.path:
    sys.path.insert(0, STRAT_DIR)

from strategy_runtime import BaseStrategy, run_scan  # noqa: E402


class SampleMaStrategy(BaseStrategy):
    name = "範例：5 日均線教學模板"

    def filter_symbol(self, symbol: str, bars: list) -> bool:
        if len(bars) < 5:
            return False
        closes = [b["close"] for b in bars]
        ma5 = sum(closes[-5:]) / 5.0
        # TODO: 請替換為您自己的選股條件
        return closes[-1] > ma5


if __name__ == "__main__":
    hits = run_scan(SampleMaStrategy())
    print("符合條件標的（教學模擬資料）：", hits)
