# -*- coding: utf-8 -*-
# 由「策略生成」用 Claude 產生；可以直接手改
from strategy_runtime import BaseStrategy, closes, ma, to_weekly, cross_up

TITLE = "週均線20黃金交叉60"
NL = "週均線20 黃金交叉60"
LOGIC = "週線 20 週均線（20MA）在最新一週由下往上穿越 60 週均線（60MA），即上週 20MA ≤ 60MA 且本週 20MA > 60MA。"


class Strategy(BaseStrategy):
    name = TITLE
    bars_needed = 340

    def filter_symbol(self, symbol, bars):
        if not bars:
            return False
        weekly = to_weekly(bars)
        if len(weekly) < 61:
            return False
        c = closes(weekly)
        ma20 = ma(c, 20)
        ma60 = ma(c, 60)
        if ma20[-1] is None or ma20[-2] is None:
            return False
        if ma60[-1] is None or ma60[-2] is None:
            return False
        return bool(cross_up(ma20, ma60))
