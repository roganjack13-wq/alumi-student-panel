# -*- coding: utf-8 -*-
"""
教學用模擬資料產生器（Mock Data）。
僅供學員版骨架展示 UI 外皮與資料流，不含真實市場快取或個人自選名單。
學員可於此替換為自己的行情或資料庫介面。
"""
import math
import random
from datetime import datetime, timedelta


# 公開教學示範標的（非個人自選名單）
DEMO_POSITIONS = [
    {"code": "2330", "name": "台積電", "qty": 2000, "cost": 980.0, "price": 1025.0, "stop": 950.0, "target": 1100.0},
    {"code": "2317", "name": "鴻海", "qty": 5000, "cost": 185.0, "price": 192.5, "stop": 175.0, "target": 215.0},
    {"code": "2454", "name": "聯發科", "qty": 1000, "cost": 1280.0, "price": 1255.0, "stop": 1200.0, "target": 1400.0},
    {"code": "NVDA.CFD", "name": "NVIDIA", "qty": 20, "cost": 132.5, "price": 138.2, "stop": 125.0, "target": 150.0},
]

DEMO_WATCHLIST = [
    {"code": "2330", "name": "台積電", "close": 1025.0, "pct": 1.49, "volume": 32500, "industry": "半導體"},
    {"code": "2317", "name": "鴻海", "close": 192.5, "pct": 2.12, "volume": 64200, "industry": "其他電子"},
    {"code": "2454", "name": "聯發科", "close": 1255.0, "pct": -1.18, "volume": 8400, "industry": "半導體"},
    {"code": "2308", "name": "台達電", "close": 388.0, "pct": 0.65, "volume": 5100, "industry": "電子零組件"},
    {"code": "2881", "name": "富邦金", "close": 91.2, "pct": 0.00, "volume": 18900, "industry": "金融保險"},
    {"code": "0050", "name": "元大台灣50", "close": 195.8, "pct": 0.93, "volume": 12400, "industry": "ETF"},
    {"code": "NVDA.CFD", "name": "NVIDIA", "close": 138.2, "pct": 2.85, "volume": 154000, "industry": "美股科技"},
    {"code": "AAPL.CFD", "name": "Apple", "close": 234.6, "pct": -0.42, "volume": 48200, "industry": "美股科技"},
]

DEMO_HEATMAP = [
    {"name": "半導體", "pct": 1.65, "weight": 38},
    {"name": "金融保險", "pct": 0.35, "weight": 18},
    {"name": "AI伺服器", "pct": 2.40, "weight": 16},
    {"name": "航運", "pct": -1.20, "weight": 10},
    {"name": "生技醫療", "pct": -0.55, "weight": 8},
    {"name": "綠能儲能", "pct": 0.88, "weight": 10},
]


def generate_mock_bars(symbol: str, count: int = 60, interval: str = "day"):
    """產生教學用模擬 K 線。日K 為交易日 YYYY-MM-DD；分K 為 unix 秒。週K 請由日K 合成，不要獨立亂數。"""
    seed = sum(ord(c) for c in (symbol or "2330"))
    rng = random.Random(seed + (0 if interval == "day" else 33))
    base = 100.0 + (seed % 900)
    now = datetime.now()
    times = []
    if interval == "min":
        d, days = now.date(), []
        need = max(1, int(math.ceil(count / 78.0)))
        while len(days) < need:
            if d.weekday() < 5:
                days.append(d)
            d -= timedelta(days=1)
        days.reverse()
        for day in days:
            t0 = datetime(day.year, day.month, day.day, 9, 30)
            for i in range(78):
                dt = t0 + timedelta(minutes=5 * i)
                times.append(int((dt - datetime(1970, 1, 1)).total_seconds()))
                if len(times) >= count:
                    break
            if len(times) >= count:
                break
    else:
        d = now.date()
        while len(times) < count:
            if d.weekday() < 5:
                times.append(d.isoformat())
            d -= timedelta(days=1)
        times.reverse()
    bars = []
    price = base
    for i, t in enumerate(times[:count]):
        drift = math.sin(i * 0.25) * 1.2 + rng.uniform(-1.8, 1.9)
        o = round(price, 2)
        c = round(max(1.0, o + drift), 2)
        h = round(max(o, c) + rng.uniform(0.2, 2.0), 2)
        l = round(min(o, c) - rng.uniform(0.2, 2.0), 2)
        v = rng.randint(1000, 50000)
        bars.append({
            "time": t,
            "open": o,
            "high": h,
            "low": l,
            "close": c,
            "volume": v,
            "value": v,
        })
        price = c
    return bars


# ---------------------------------------------------------------- 真實資料模式（ALUMI_REAL=1）
# 用「登入連接_真實資料.bat」開啟時：K 線改讀雪鴞本機資料／群益同步檔與行情中樞，
# 自選清單換成最近一個交易日的真實收盤。拿不到的標的（例如沒有資料的 CFD）保留原本示範值。
REAL_MODE = False
try:
    import os as _os
    import sys as _sys
    if _os.environ.get("ALUMI_REAL") == "1":
        _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "真實資料"))
        import real_data as _real

        _mock_bars = generate_mock_bars

        def generate_mock_bars(symbol: str, count: int = 60, interval: str = "day"):  # noqa: F811
            """真實模式：先拿真實 K 線；日 K 拿不到才退回模擬（分 K 拿不到就回空，不混假資料）。"""
            got = _real.bars(symbol, count=count, interval=interval)
            if got or interval != "day":
                return got
            return _mock_bars(symbol, count=count, interval=interval)

        for _w in DEMO_WATCHLIST:
            _q = _real.quote(_w["code"])
            if _q:
                _w.update(close=_q["close"], pct=_q["pct"], volume=_q["volume"], date=_q["date"], real=True)
        DEMO_WATCHLIST[:] = [_w for _w in DEMO_WATCHLIST if _w.get("real")]   # 沒有真實資料的不留
        REAL_MODE = True
except Exception as _exc:  # noqa: BLE001
    print("[真實資料] 載入失敗，改用模擬資料：%s" % _exc)
