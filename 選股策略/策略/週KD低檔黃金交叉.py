# -*- coding: utf-8 -*-
# 由「策略生成」用 Claude 產生；可以直接手改
from strategy_runtime import BaseStrategy, to_weekly, kd, cross_up

TITLE = "週KD低檔黃金交叉"
NL = "周KD低於20 黃金交叉"
LOGIC = "週 KD(9) 的 K 值低於 20，且本週 K 由下往上穿越 D（黃金交叉）"


class Strategy(BaseStrategy):
    name = TITLE
    bars_needed = 260

    def filter_symbol(self, symbol, bars):
        if not bars or len(bars) < 100:
            return False
        weekly = to_weekly(bars)
        if not weekly or len(weekly) < 15:
            return False
        K, D = kd(weekly, 9)
        if not K or not D or len(K) < 2 or len(D) < 2:
            return False
        if K[-1] is None or D[-1] is None or K[-2] is None or D[-2] is None:
            return False
        if K[-1] >= 20:
            return False
        return bool(cross_up(K, D, -1))
