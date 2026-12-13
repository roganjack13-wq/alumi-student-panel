# -*- coding: utf-8 -*-
"""
選股策略執行引擎（學員版骨架）。
- 定義統一的 StrategyContext / BaseStrategy 介面
- 示範如何批次掃描標的清單並回傳符合條件的清單
- 不包含任何課程實戰策略腳本
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COURSE_SKELETON = os.path.dirname(HERE)
FRONT_DIR = os.path.join(COURSE_SKELETON, "前端版面")
if FRONT_DIR not in sys.path:
    sys.path.insert(0, FRONT_DIR)

from mock_data import DEMO_WATCHLIST, generate_mock_bars  # noqa: E402


class BaseStrategy:
    """學員自訂選股策略的基底類別。"""

    name = "未命名策略"
    bars_needed = 60      # 真實模式每檔給幾根日 K（週 KD、季線等要更多，例如 260）

    def filter_symbol(self, symbol: str, bars: list) -> bool:
        """
        TODO: 學員請覆寫此方法，回傳 True 表示該標的符合進場／篩選條件。
        bars 內每筆為 dict: {time, open, high, low, close, volume}
        """
        raise NotImplementedError("請於子類別實作 filter_symbol()")


# ---------------------------------------------------------------- 常用指標（策略檔可直接 import 使用）
def closes(bars):
    return [float(b["close"]) for b in bars]


def ma(values, n):
    """簡單移動平均，回傳與 values 等長的 list，前 n-1 筆為 None。"""
    out, s = [], 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def ema(values, n):
    out, k, cur = [], 2.0 / (n + 1), None
    for v in values:
        cur = v if cur is None else cur + k * (v - cur)
        out.append(cur)
    return out


def to_weekly(bars):
    """日 K → 週 K（依 ISO 週合併；time 為該週最後一個交易日）。"""
    import datetime as _dt
    out, key = [], None
    for b in bars:
        t = str(b["time"])[:10]
        try:
            k = _dt.date.fromisoformat(t).isocalendar()[:2]
        except ValueError:
            continue
        if k != key:
            out.append(dict(time=t, open=b["open"], high=b["high"], low=b["low"], close=b["close"],
                            volume=b.get("volume") or 0))
            key = k
        else:
            w = out[-1]
            w.update(time=t, high=max(w["high"], b["high"]), low=min(w["low"], b["low"]), close=b["close"],
                     volume=(w["volume"] or 0) + (b.get("volume") or 0))
    return out


def to_monthly(bars):
    out, key = [], None
    for b in bars:
        t = str(b["time"])[:10]
        k = t[:7]
        if k != key:
            out.append(dict(time=t, open=b["open"], high=b["high"], low=b["low"], close=b["close"],
                            volume=b.get("volume") or 0))
            key = k
        else:
            w = out[-1]
            w.update(time=t, high=max(w["high"], b["high"]), low=min(w["low"], b["low"]), close=b["close"],
                     volume=(w["volume"] or 0) + (b.get("volume") or 0))
    return out


def kd(bars, n=9):
    """台灣常用 KD（RSV 期數 n，K、D 以 1/3 平滑，初值 50）。回傳 (K list, D list)。"""
    K, D, k, d = [], [], 50.0, 50.0
    for i in range(len(bars)):
        win = bars[max(0, i - n + 1): i + 1]
        hi, lo = max(x["high"] for x in win), min(x["low"] for x in win)
        rsv = 50.0 if hi == lo else (bars[i]["close"] - lo) / (hi - lo) * 100
        k = k * 2 / 3 + rsv / 3
        d = d * 2 / 3 + k / 3
        K.append(k)
        D.append(d)
    return K, D


def rsi(values, n=14):
    out, up, dn = [None], 0.0, 0.0
    for i in range(1, len(values)):
        ch = values[i] - values[i - 1]
        u, d = max(ch, 0.0), max(-ch, 0.0)
        if i <= n:
            up += u / n
            dn += d / n
        else:
            up = (up * (n - 1) + u) / n
            dn = (dn * (n - 1) + d) / n
        out.append(None if i < n else (100.0 if dn == 0 else 100 - 100 / (1 + up / dn)))
    return out


def macd(values, fast=12, slow=26, signal=9):
    """回傳 (DIF, MACD訊號線, 柱狀體)。"""
    dif = [a - b for a, b in zip(ema(values, fast), ema(values, slow))]
    sig = ema(dif, signal)
    return dif, sig, [a - b for a, b in zip(dif, sig)]


def cross_up(a, b, i=-1):
    """a 在第 i 根由下往上穿越 b（b 可為數字）。"""
    try:
        bb = b if isinstance(b, (list, tuple)) else [b] * len(a)
        return None not in (a[i - 1], a[i], bb[i - 1], bb[i]) and a[i - 1] <= bb[i - 1] and a[i] > bb[i]
    except IndexError:
        return False


def cross_down(a, b, i=-1):
    try:
        bb = b if isinstance(b, (list, tuple)) else [b] * len(a)
        return None not in (a[i - 1], a[i], bb[i - 1], bb[i]) and a[i - 1] >= bb[i - 1] and a[i] < bb[i]
    except IndexError:
        return False


def _real_universe(count=60):
    if os.environ.get("ALUMI_REAL") != "1":
        return None
    try:
        rd_dir = os.path.join(COURSE_SKELETON, "真實資料")
        if rd_dir not in sys.path:
            sys.path.insert(0, rd_dir)
        import real_data
        return real_data.universe_bars(count)
    except Exception as exc:  # noqa: BLE001
        print("[真實資料] 全市場日 K 讀取失敗，改用示範：%s" % exc)
        return None


def run_scan(strategy: BaseStrategy, symbols=None) -> list:
    """執行選股掃描骨架流程。"""
    count = max(30, min(int(getattr(strategy, "bars_needed", 60) or 60), 1500))
    real = _real_universe(count)
    if real is not None:          # 真實模式：雪鴞全市場上市櫃（含 ETF）最近 60 根日 K
        targets = symbols or list(real)
    else:
        targets = symbols or [item["code"] for item in DEMO_WATCHLIST]
    matched = []
    for sym in targets:
        bars = real.get(sym, []) if real is not None else generate_mock_bars(sym, count=30, interval="day")
        if not bars:
            continue
        try:
            ok = strategy.filter_symbol(sym, bars)
        except Exception:  # noqa: BLE001  單一標的算不出來就跳過，不讓整個掃描失敗
            ok = False
        if ok:
            matched.append({"symbol": sym, "last_close": bars[-1]["close"]})
    return matched
