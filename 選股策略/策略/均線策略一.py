# -*- coding: utf-8 -*-
# 由「策略生成」用 Claude 產生；可以直接手改
from strategy_runtime import BaseStrategy, closes, ma

TITLE = "均線策略一"
NL = "突破240日均線"
LOGIC = "最新一根日 K 收盤價由下往上突破 240 日均線：前一日收盤價 ≤ 前一日 240MA，且最新收盤價 > 最新 240MA。"


class Strategy(BaseStrategy):
    name = TITLE
    bars_needed = 280

    def filter_symbol(self, symbol, bars):
        if not bars or len(bars) < 242:
            return False
        c = closes(bars)
        m = ma(c, 240)
        if m[-1] is None or m[-2] is None:
            return False
        return c[-2] <= m[-2] and c[-1] > m[-1]
