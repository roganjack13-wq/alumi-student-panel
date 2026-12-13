# -*- coding: utf-8 -*-
# 由「策略生成」用 Claude 產生；可以直接手改
from strategy_runtime import BaseStrategy, closes, ma, to_monthly, cross_up
TITLE = "月均線20黃金交叉60"
NL = "用月均線20 黃金交叉60"
LOGIC = "⚠ 資料不足：本機只有約 48 個月日 K，月線 60MA 算不出來，一定選不到。建議改用較短期數（如月線 10MA 穿越 20MA）或改用週線。原始邏輯：月線 20MA 由下往上穿越月線 60MA（最新一根月 K 成立，需至少 61 根月 K）。"

class Strategy(BaseStrategy):
    name = TITLE
    bars_needed = 1000

    def filter_symbol(self, symbol, bars):
        monthly = to_monthly(bars)
        if monthly is None or len(monthly) < 61:
            return False
        c = closes(monthly)
        m20 = ma(c, 20)
        m60 = ma(c, 60)
        if m20[-1] is None or m20[-2] is None or m60[-1] is None or m60[-2] is None:
            return False
        return bool(cross_up(m20, m60))
