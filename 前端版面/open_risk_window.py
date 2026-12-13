# -*- coding: utf-8 -*-
"""風控警示：依雲端監控「選擇條件」畫面。現價優先券商即時通道，沒有再退雪鴞日K。"""
import os
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
COURSE = os.path.dirname(HERE)
STRAT = os.path.join(COURSE, "選股策略")
for p in (HERE, COURSE, STRAT):
    if p not in sys.path:
        sys.path.insert(0, p)

# 學員版：不寫死本機私人路徑；若環境有推播模組才載入
_TG_DIR = os.environ.get("TELEGRAM_PUSH_DIR") or os.path.join(COURSE, "telegram")   # 預設：骨架內 telegram\push.py
if _TG_DIR and os.path.isdir(_TG_DIR) and _TG_DIR not in sys.path:
    sys.path.insert(0, _TG_DIR)

SIGNAL_GREEN = "#2f8a3a"
SIGNAL_RED = "#c0392b"


def _tg_mod():
    import push as telegram_push

    return telegram_push


def signal_is_green(armed, last_ok):
    return bool(armed and last_ok)


def next_mobile_action(armed, last_ok):
    """綠燈：送出當前警示後關閉；紅燈：getMe 重連成功後送測試訊息。"""
    if signal_is_green(armed, last_ok):
        return "send_then_off"
    return "reconnect_test"


def _father_bot_status():
    try:
        return _tg_mod().connection_status()
    except Exception:
        return False, False, "連線異常"


def _father_bot_notify(alert_type, symbol, value, threshold, extra="", stock_name=""):
    try:
        return bool(
            _tg_mod().notify_risk(
                alert_type,
                symbol,
                value,
                threshold,
                extra=extra,
                async_=False,
                force=True,
                stock_name=stock_name,
            )
        )
    except Exception:
        return False

def _push_detail():
    try:
        return _tg_mod().last_results_text()
    except Exception:
        return ""


FONT = "Microsoft JhengHei"
BG = "#f0f0f0"
BG_LEFT = "#ffffff"
BG_RIGHT = "#f3f3f3"
BG_BAR = "#e8eef6"
FG = "#222222"
FG_MUTED = "#888888"
LONG_BG = "#f8d9d9"
LONG_FG = "#b33a3a"
SHORT_BG = "#d9ecd9"
SHORT_FG = "#2f8a3a"
PICK_BG = "#fff4b0"
BTN_OK = "#3d5a80"
MAX_COND = 50
PX_PLACEHOLDER = "現價 --"
REFRESH_MS = 2500
NOTIFY_ONCE = "警示一次"
NOTIFY_HOURLY = "每小時警示一次"
NOTIFY_DAILY = "每天警示"
NOTIFY_CHOICES = (NOTIFY_ONCE, NOTIFY_HOURLY, NOTIFY_DAILY)
HOUR = timedelta(hours=1)
DAILY_TTL = 60.0
RUSH_SEC = 300.0
NEAR_LIMIT_PCT = 1.0
LIMIT_RATE = 0.10
_FEEDS = {}
_DAILY_CACHE = {}
_DAILY_TS = {}

# 有數字門檻／可直接比價的條件才評估；模糊判斷、缺成交明細／指標資料的只進列表。
PATTERN_SKIP = {
    "拉尾盤", "開低走高", "開高後不拉回", "火箭後拉回", "當日高點回檔",
    "殺尾盤", "開高走低", "開低後不反彈", "急挫後回彈", "當日低點反彈",
    "漲停打開", "漲停後持續成交", "漲停後即將鎖死",
    "跌停打開", "跌停後持續成交", "跌停後即將鎖死",
    "估計量放大", "爆量上漲", "爆量下跌",
    "帶量突破箱型整理區", "帶量跌破箱型整理區",
    "開盤委買暴增", "開盤委賣暴增",
    "連續大單外盤", "連續大單內盤",
    "KD低檔黃金交叉", "KD高檔死亡交叉",
    "MACD黃金交叉", "MACD死亡交叉",
    "DMI買進訊號", "DMI賣出訊號",
    "MTM由負轉正", "MTM由正轉負",
    "RSI低檔黃金交叉", "RSI高檔死亡交叉",
    "跌破布林軌道線下緣", "突破布林軌道線上緣",
    "負乖離過大", "正乖離過大",
    "OBV多頭排列", "OBV退潮破底",
    "SAR出現買進訊號", "SAR出現賣出訊號",
    "大戶連續買進", "大戶連續賣出",
    "大戶買盤佔比放大", "大戶賣盤佔比放大",
    "大戶轉強", "大戶轉弱",
    "大戶流入", "大戶流出",
}
DUAL_PREFIX = {"上漲且總量>=", "下跌且總量>="}


def _should_emit(item, now):
    """依頻率決定這次觸發要不要真正發出警示。last_warn 為本列上次發出時間。"""
    mode = item.get("notify") or NOTIFY_ONCE
    last = item.get("last_warn")
    if mode == NOTIFY_ONCE:
        return last is None
    if mode == NOTIFY_DAILY:
        if last is None:
            return True
        return last.date() < now.date()
    if mode in (NOTIFY_HOURLY, "每小時警示"):
        if last is None:
            return True
        return (now - last) >= HOUR
    return last is None


def _mark_emitted(item, now):
    item["last_warn"] = now

# (顯示文字, 是否要輸入設定值, 左側列標籤前綴)
PRICE_LONG = (
    ("成交價>=(設定值)", True, "成交價>="),
    ("成交價向上穿越\n(設定值)", True, "成交價向上穿越"),
    ("上漲>=(設定值)", True, "上漲>="),
    ("漲幅>=(設定值)%", True, "漲幅>="),
    ("漲幅<=(設定值)%", True, "漲幅<="),
    ("開高", False, "開高"),
    ("成交價漲停", False, "成交價漲停"),
    ("成交價即將漲停", False, "成交價即將漲停"),
    ("漲停打開", False, "漲停打開"),
    ("漲停後持續成交", False, "漲停後持續成交"),
    ("漲停後即將鎖死", False, "漲停後即將鎖死"),
    ("急拉(設定值)%", True, "急拉"),
    ("拉尾盤", False, "拉尾盤"),
    ("開低走高", False, "開低走高"),
    ("開高後不拉回", False, "開高後不拉回"),
    ("火箭後拉回", False, "火箭後拉回"),
    ("當日高點回檔", False, "當日高點回檔"),
)
PRICE_SHORT = (
    ("成交價<=(設定值)", True, "成交價<="),
    ("成交價向下跌破\n(設定值)", True, "成交價向下跌破"),
    ("下跌>=(設定值)", True, "下跌>="),
    ("跌幅>=(設定值)%", True, "跌幅>="),
    ("跌幅<=(設定值)%", True, "跌幅<="),
    ("開低", False, "開低"),
    ("成交價跌停", False, "成交價跌停"),
    ("成交價即將跌停", False, "成交價即將跌停"),
    ("跌停打開", False, "跌停打開"),
    ("跌停後持續成交", False, "跌停後持續成交"),
    ("跌停後即將鎖死", False, "跌停後即將鎖死"),
    ("急跌(設定值)%", True, "急跌"),
    ("殺尾盤", False, "殺尾盤"),
    ("開高走低", False, "開高走低"),
    ("開低後不反彈", False, "開低後不反彈"),
    ("急挫後回彈", False, "急挫後回彈"),
    ("當日低點反彈", False, "當日低點反彈"),
)
KEY_LONG = (
    ("即將創5日新高", False, "即將創5日新高"),
    ("即將創10日新高", False, "即將創10日新高"),
    ("即將創20日新高", False, "即將創20日新高"),
    ("創5日新高", False, "創5日新高"),
    ("創10日新高", False, "創10日新高"),
    ("創20日新高", False, "創20日新高"),
    ("突破5日均線", False, "突破5日均線"),
    ("突破10日均線", False, "突破10日均線"),
    ("突破20日均線", False, "突破20日均線"),
    ("股價突破糾結均線", False, "股價突破糾結均線"),
    ("股價突破外資成本線", False, "股價突破外資成本線"),
    ("股價突破投信成本線", False, "股價突破投信成本線"),
    ("股價突破主力成本線", False, "股價突破主力成本線"),
)
KEY_SHORT = (
    ("即將創5日新低", False, "即將創5日新低"),
    ("即將創10日新低", False, "即將創10日新低"),
    ("即將創20日新低", False, "即將創20日新低"),
    ("創5日新低", False, "創5日新低"),
    ("創10日新低", False, "創10日新低"),
    ("創20日新低", False, "創20日新低"),
    ("跌破5日均線", False, "跌破5日均線"),
    ("跌破10日均線", False, "跌破10日均線"),
    ("跌破20日均線", False, "跌破20日均線"),
    ("股價跌破糾結均線", False, "股價跌破糾結均線"),
    ("股價跌破外資成本線", False, "股價跌破外資成本線"),
    ("股價跌破投信成本線", False, "股價跌破投信成本線"),
    ("股價跌破主力成本線", False, "股價跌破主力成本線"),
)
EMPTY = ()
# 量能：白鈕為多空共用（全部＝雙方合併）；紅多方／綠空方互為鏡像。截圖「見頂」類標籤略過。
VOL_BOTH = (
    ("單量>=(設定值)", True, "單量>="),
    ("總量>=(設定值)", True, "總量>="),
    ("估計量放大", False, "估計量放大"),
    ("總量創(設定值)日新高", True, "總量創N日新高"),
    ("總量突破(設定值)日均量", True, "總量突破N日均量"),
)
VOL_LONG = (
    ("連續(設定值)筆大單外盤成交", True, "連續大單外盤"),
    ("上漲>=(設定值1)%且總量>=(設定值2)", True, "上漲且總量>="),
    ("爆量上漲", False, "爆量上漲"),
    ("帶量突破箱型整理區", False, "帶量突破箱型整理區"),
    ("開盤委買暴增", False, "開盤委買暴增"),
)
VOL_SHORT = (
    ("連續(設定值)筆大單內盤成交", True, "連續大單內盤"),
    ("下跌>=(設定值1)%且總量>=(設定值2)", True, "下跌且總量>="),
    ("爆量下跌", False, "爆量下跌"),
    ("帶量跌破箱型整理區", False, "帶量跌破箱型整理區"),
    ("開盤委賣暴增", False, "開盤委賣暴增"),
)
# 形態截圖與量能重複，未自行發明按鈕；待補圖。
SHAPE_LONG = EMPTY
SHAPE_SHORT = EMPTY
IND_LONG = (
    ("KD低檔黃金交叉", False, "KD低檔黃金交叉"),
    ("MACD黃金交叉", False, "MACD黃金交叉"),
    ("DMI買進訊號", False, "DMI買進訊號"),
    ("MTM由負轉正", False, "MTM由負轉正"),
    ("RSI低檔黃金交叉", False, "RSI低檔黃金交叉"),
    ("跌破布林軌道線下緣", False, "跌破布林軌道線下緣"),
    ("負乖離過大", False, "負乖離過大"),
    ("OBV多頭排列", False, "OBV多頭排列"),
    ("SAR出現買進訊號", False, "SAR出現買進訊號"),
)
IND_SHORT = (
    ("KD高檔死亡交叉", False, "KD高檔死亡交叉"),
    ("MACD死亡交叉", False, "MACD死亡交叉"),
    ("DMI賣出訊號", False, "DMI賣出訊號"),
    ("MTM由正轉負", False, "MTM由正轉負"),
    ("RSI高檔死亡交叉", False, "RSI高檔死亡交叉"),
    ("突破布林軌道線上緣", False, "突破布林軌道線上緣"),
    ("正乖離過大", False, "正乖離過大"),
    ("OBV退潮破底", False, "OBV退潮破底"),
    ("SAR出現賣出訊號", False, "SAR出現賣出訊號"),
)
BIG_LONG = (
    ("大戶連續買進", False, "大戶連續買進"),
    ("大戶買盤佔比放大", False, "大戶買盤佔比放大"),
    ("大戶轉強", False, "大戶轉強"),
    ("大戶流入", False, "大戶流入"),
)
BIG_SHORT = (
    ("大戶連續賣出", False, "大戶連續賣出"),
    ("大戶賣盤佔比放大", False, "大戶賣盤佔比放大"),
    ("大戶轉弱", False, "大戶轉弱"),
    ("大戶流出", False, "大戶流出"),
)
CATS = ("價格", "量能", "型態", "關鍵價格", "技術指標", "大戶動向", "事件")
CATALOG = {
    "價格": {"long": PRICE_LONG, "short": PRICE_SHORT},
    "量能": {"both": VOL_BOTH, "long": VOL_LONG, "short": VOL_SHORT},
    "型態": {"long": SHAPE_LONG, "short": SHAPE_SHORT},
    "關鍵價格": {"long": KEY_LONG, "short": KEY_SHORT},
    "技術指標": {"long": IND_LONG, "short": IND_SHORT},
    "大戶動向": {"long": BIG_LONG, "short": BIG_SHORT},
    "事件": {"long": EMPTY, "short": EMPTY},
}


def _norm_code(raw):
    t = str(raw or "").strip().upper()
    for suf in (".TW", ".TWO", ".OTC", ".TSE"):
        if t.endswith(suf):
            t = t[: -len(suf)]
    t = t.split()[-1] if t.split() else t
    return t.strip("()（）")


def _feed(port, name):
    key = (port, name)
    if key in _FEEDS:
        return _FEEDS[key]
    try:
        import live_feed
        cli = live_feed.LiveFeedClient(port=port, name=name)
        cli.start()
        _FEEDS[key] = cli
        return cli
    except Exception:
        _FEEDS[key] = None
        return None


def _pos(v):
    try:
        x = float(v)
        return x if x == x and x > 0 else None
    except (TypeError, ValueError):
        return None


def _trim_num_s(x):
    s = ("%s" % x).rstrip("0").rstrip(".") if "." in ("%s" % x) else ("%s" % x)
    return s


def _pair_nums(value):
    s = str(value or "").replace("%", "").replace("，", ",").strip()
    for sep in ("|", ",", "/", " "):
        if sep in s:
            parts = [p.strip() for p in s.split(sep) if p.strip()]
            if len(parts) >= 2:
                try:
                    return float(parts[0]), float(parts[1])
                except (TypeError, ValueError):
                    return None, None
    return None, None


def _tick_size(p):
    if p < 10:
        return 0.01
    if p < 50:
        return 0.05
    if p < 100:
        return 0.10
    if p < 500:
        return 0.50
    if p < 1000:
        return 1.0
    return 5.0


def _round_tick(p):
    t = _tick_size(float(p))
    return round(round(p / t) * t, 6)


def _limit_up(prev):
    return _round_tick(prev * (1.0 + LIMIT_RATE))


def _limit_down(prev):
    return _round_tick(prev * (1.0 - LIMIT_RATE))


def _bar_date(bar):
    t = (bar or {}).get("t")
    return str(t or "")[:10].replace("/", "-")


def _quote_full(code):
    try:
        import live_feed
    except Exception:
        return None, "", None
    ports = []
    if hasattr(live_feed, "SKCOM_FEED_PORT"):
        ports.append((live_feed.SKCOM_FEED_PORT, "群益"))
    if hasattr(live_feed, "CFD_FEED_PORT"):
        ports.append((live_feed.CFD_FEED_PORT, "群益CFD"))
    for port, name in ports:
        cli = _feed(port, name)
        if cli is None:
            continue
        try:
            cli.request_quotes([code])
        except Exception:
            pass
        try:
            q = cli.quote_by_base(code) or cli.quote(code)
            px = live_feed.quote_px(q) if q else None
            if px:
                return q, name, float(px)
        except Exception:
            continue
    return None, "", None


def _daily_bars(code, n=6):
    now = time.time()
    hit = _DAILY_CACHE.get(code)
    if hit is not None and now - _DAILY_TS.get(code, 0) < DAILY_TTL:
        return hit
    try:
        from universe import daily_ohlc, ping_18766
        if ping_18766():
            bars = daily_ohlc(code, n=n) or []
            if bars:
                _DAILY_CACHE[code] = bars
                _DAILY_TS[code] = now
                return bars
    except Exception:
        pass
    if os.environ.get("ALUMI_REAL") == "1":   # 真實模式：雪鴞／群益日 K，不用示範資料
        try:
            sys.path.insert(0, os.path.join(COURSE, "真實資料"))
            import real_data
            rows = real_data.bars(code, int(n or 6), "day") or []
            bars = [{"t": b["time"], "o": b["open"], "h": b["high"], "l": b["low"], "c": b["close"],
                     "v": b.get("volume") or 0} for b in rows]
            if bars:
                _DAILY_CACHE[code] = bars
                _DAILY_TS[code] = now
            return bars
        except Exception:
            return []
    try:
        import q2_chart
        rows = (q2_chart.mock_pack(code).get("day") or [])[-int(n or 6):]
        bars = []
        for b in rows:
            bars.append({
                "t": b.get("time"), "o": b.get("open"), "h": b.get("high"),
                "l": b.get("low"), "c": b.get("close"), "v": b.get("value") or b.get("volume") or 0,
            })
        if bars:
            _DAILY_CACHE[code] = bars
            _DAILY_TS[code] = now
            return bars
    except Exception:
        pass
    return hit or []


def snap_one(code):
    code = _norm_code(code)
    if not code:
        return None
    q, src, px = _quote_full(code)
    bars = _daily_bars(code, 25)
    if not px and bars:
        px = _pos(bars[-1].get("c"))
        src = src or "雪鴞日K"
    if not px:
        return None
    today = datetime.now().strftime("%Y-%m-%d")
    prev = o = h = l = None
    if bars:
        last = bars[-1]
        if _bar_date(last) == today:
            o, h, l = _pos(last.get("o")), _pos(last.get("h")), _pos(last.get("l"))
            if len(bars) >= 2:
                prev = _pos(bars[-2].get("c"))
        else:
            prev = _pos(last.get("c"))
    if q:
        prev = prev or _pos(q.get("ref"))
        h = _pos(q.get("high")) or h
        l = _pos(q.get("low")) or l
    vols = []
    for b in bars or []:
        vols.append(_pos(b.get("v")) or 0.0)
    volume = None
    last_qty = None
    if q:
        for k in ("vol", "volume", "qty", "tqty", "nTQty"):
            volume = volume or _pos(q.get(k))
        last_qty = _pos(q.get("last_qty") or q.get("deal_qty") or q.get("nQty") or q.get("qty"))
    if volume is None and vols:
        volume = vols[-1]
    return {
        "px": px, "src": src, "prev": prev, "open": o, "high": h, "low": l,
        "volume": volume, "last_qty": last_qty, "vols": vols,
    }


class RiskApp(tk.Tk):
    def __init__(self):
        tk.Tk.__init__(self)
        self.title("風控警示")
        self.configure(bg=BG)
        self.update_idletasks()
        sw, sh = max(1, self.winfo_screenwidth()), max(1, self.winfo_screenheight())
        w = max(980, min(1180, int(sw * 0.72)))
        h = max(640, min(780, int(sh * 0.78)))
        self.geometry("%dx%d+%d+40" % (w, h, max(0, (sw - w) // 2)))
        self.minsize(900, 560)
        self.lift()
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))
        self.side = "long"
        self.cat = "價格"
        self.conds = []
        self._pick_key = None
        self.px_by_code = {}
        self.snap_by_code = {}
        self._last_px = {}
        self._px_hist = {}
        self.px_src = ""
        self._px_busy = False
        self._px_lbls = []
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.after(300, self._kick_px)
        self.after(REFRESH_MS, self._poll_px)

    def _build(self):
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        left = tk.Frame(body, bg=BG_LEFT, width=580)
        left.pack(side="left", fill="y", padx=(18, 0))
        left.pack_propagate(False)
        right = tk.Frame(body, bg=BG_RIGHT)
        right.pack(side="left", fill="both", expand=True)
        self._build_left(left)
        self._build_right(right)

    def _build_left(self, parent):
        top = tk.Frame(parent, bg=BG_LEFT, highlightbackground="#d0d5dc", highlightthickness=1)
        top.pack(fill="x")
        tk.Button(
            top, text="返回", font=(FONT, 11, "bold"), fg="#3a6ea5", bg=BG_LEFT, relief="flat",
            bd=0, cursor="hand2", command=self.destroy
        ).pack(side="left", padx=(8, 4), pady=8)
        self.code_var = tk.StringVar()
        self.code_ent = tk.Entry(
            top, textvariable=self.code_var, font=(FONT, 12), width=12,
            fg=FG_MUTED, bg="#ffffff", insertbackground=FG, relief="solid", bd=1)
        self.code_ent.pack(side="left", padx=(4, 6), ipady=4)
        self._code_hint = True
        self.code_var.set("輸入代碼 如 2330")
        self.code_ent.bind("<FocusIn>", self._code_in)
        self.code_ent.bind("<FocusOut>", self._code_out)
        self.code_ent.bind("<KeyRelease>", self._on_code_key)
        self.code_ent.bind("<Return>", self._on_code_key)
        # 左欄同一列最右：綠／紅燈 + 行動訊號（開關寫入 telegram/push_state.ini）
        right_tools = tk.Frame(top, bg=BG_LEFT)
        right_tools.pack(side="right", padx=(8, 12), pady=4)
        self.signal_light = tk.Label(
            right_tools, text="●", font=(FONT, 16, "bold"),
            fg=SIGNAL_RED, bg=BG_LEFT, cursor="hand2",
        )
        self.signal_light.pack(side="left", padx=(0, 4))
        self.signal_light.bind("<Button-1>", lambda _e: self._send_mobile_signal())
        self.btn_mobile_signal = tk.Button(
            right_tools, text="行動訊號", font=(FONT, 11, "bold"),
            fg="#ffffff", bg=BTN_OK, relief="flat", bd=0, cursor="hand2",
            command=self._send_mobile_signal, padx=10,
        )
        self.btn_mobile_signal.pack(side="left")
        tk.Button(
            right_tools, text="⚙ 推播設定", font=(FONT, 10),
            fg="#333333", bg="#e6e6e6", relief="flat", bd=0, cursor="hand2",
            command=self._open_push_settings, padx=8,
        ).pack(side="left", padx=(6, 0))
        self._signal_busy = False
        self._refresh_signal_light()
        self.after(200, self._probe_signal_async)

        info = tk.Frame(parent, bg=BG_LEFT)
        info.pack(fill="x", padx=12, pady=(10, 4))
        self.count_lbl = tk.Label(
            info, text="共 0 個條件 (上限 %d 個)" % MAX_COND, font=(FONT, 9),
            fg=FG_MUTED, bg=BG_LEFT, anchor="w")
        self.count_lbl.pack(side="left")
        self.px_lbl = tk.Label(
            parent, text="現價 --", font=(FONT, 10),
            fg=FG_MUTED, bg=BG_LEFT, anchor="w")
        self.px_lbl.pack(fill="x", padx=12, pady=(0, 4))

        wrap = tk.Frame(parent, bg=BG_LEFT)
        wrap.pack(fill="both", expand=True, padx=(10, 0))
        self.list_canvas = tk.Canvas(wrap, bg=BG_LEFT, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.list_canvas.yview)
        self.list_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.list_canvas.pack(side="left", fill="both", expand=True)
        self.list_inner = tk.Frame(self.list_canvas, bg=BG_LEFT)
        self._list_win = self.list_canvas.create_window((0, 0), window=self.list_inner, anchor="nw")

        def _cfg(_e=None):
            try:
                self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all"))
                self.list_canvas.itemconfigure(self._list_win, width=max(1, int(self.list_canvas.winfo_width())))
            except tk.TclError:
                pass

        self.list_inner.bind("<Configure>", _cfg)
        self.list_canvas.bind("<Configure>", _cfg)
        self._refresh_list()

    def _build_right(self, parent):
        tk.Label(
            parent, text="選擇條件", font=(FONT, 16, "bold"), fg="#2a4d8f", bg=BG_RIGHT
        ).pack(pady=(10, 4))
        side_row = tk.Frame(parent, bg=BG_RIGHT)
        side_row.pack(fill="x", padx=16)
        self.side_btns = {}
        for key, lab in (("all", "全部"), ("long", "多方"), ("short", "空方")):
            b = tk.Button(
                side_row, text=lab, font=(FONT, 11), relief="flat", bd=0, cursor="hand2",
                command=lambda k=key: self._set_side(k))
            b.pack(side="left", fill="x", expand=True, ipady=6)
            self.side_btns[key] = b
        cat_row = tk.Frame(parent, bg=BG_RIGHT)
        cat_row.pack(fill="x", padx=16, pady=(2, 8))
        self.cat_btns = {}
        for name in CATS:
            b = tk.Button(
                cat_row, text=name, font=(FONT, 10), relief="flat", bd=0, cursor="hand2",
                command=lambda n=name: self._set_cat(n))
            b.pack(side="left", fill="x", expand=True, ipady=4)
            self.cat_btns[name] = b
        grid_wrap = tk.Frame(parent, bg=BG_RIGHT)
        grid_wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.grid_canvas = tk.Canvas(grid_wrap, bg=BG_RIGHT, highlightthickness=0, bd=0)
        gsb = tk.Scrollbar(grid_wrap, orient="vertical", command=self.grid_canvas.yview)
        self.grid_canvas.configure(yscrollcommand=gsb.set)
        gsb.pack(side="right", fill="y")
        self.grid_canvas.pack(side="left", fill="both", expand=True)
        self.grid_inner = tk.Frame(self.grid_canvas, bg=BG_RIGHT)
        self._grid_win = self.grid_canvas.create_window((0, 0), window=self.grid_inner, anchor="nw")

        def _gcfg(_e=None):
            try:
                self.grid_canvas.configure(scrollregion=self.grid_canvas.bbox("all"))
                self.grid_canvas.itemconfigure(self._grid_win, width=max(1, int(self.grid_canvas.winfo_width())))
            except tk.TclError:
                pass

        self.grid_inner.bind("<Configure>", _gcfg)
        self.grid_canvas.bind("<Configure>", _gcfg)
        self.grid_canvas.bind("<MouseWheel>", self._on_grid_wheel)
        self._paint_side()
        self._paint_cats()
        self._paint_grid()

    def _on_grid_wheel(self, e):
        try:
            self.grid_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        except tk.TclError:
            pass
        return "break"

    def _code_in(self, _e=None):
        if self._code_hint:
            self.code_var.set("")
            self.code_ent.config(fg=FG)
            self._code_hint = False

    def _code_out(self, _e=None):
        if not (self.code_var.get() or "").strip():
            self._code_hint = True
            self.code_ent.config(fg=FG_MUTED)
            self.code_var.set("輸入代碼 如 2330")
        self._sync_px_line()

    def _on_code_key(self, _e=None):
        self._sync_px_line()
        self._kick_px()
        try:
            import focus_bus
            code = self._current_code()
            if code:
                focus_bus.publish(code)
        except Exception:
            pass

    def _sync_px_line(self):
        code = self._current_code()
        try:
            self.px_lbl.config(text="現價 --　　%s" % code if code else "現價 --")
        except tk.TclError:
            pass

    def _refresh_signal_light(self):
        armed, ok, label = _father_bot_status()
        green = signal_is_green(armed, ok)
        color = SIGNAL_GREEN if green else SIGNAL_RED
        tip = "綠燈連線／點一下送出後關閉" if green else "紅燈異常或已關閉／點一下重連"
        try:
            self.signal_light.config(fg=color)
            self.btn_mobile_signal.config(
                bg="#2f8a3a" if green else BTN_OK,
            )
        except tk.TclError:
            return
        self._signal_tip = "%s（%s）" % (tip, label)

    def _open_push_settings(self):
        try:
            import push_settings
            dlg = push_settings.open_dialog(self)
            dlg.bind("<Destroy>", lambda e: self._refresh_signal_light() if e.widget is dlg else None)
        except Exception as ex:
            messagebox.showerror("推播設定", "打不開推播設定：%s" % ex, parent=self)

    def _probe_signal_async(self):
        def work():
            try:
                p = _tg_mod()
                if p.is_push_armed():
                    p.probe_connection()
            except Exception:
                pass
            try:
                self.after(0, self._refresh_signal_light)
            except tk.TclError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _mobile_payload(self):
        code = self._current_code() or "-"
        fired = [item for item in self.conds if self._cond_hit(item)]
        if fired:
            item = fired[0]
            code = item.get("code") or code
            atype = self._plain_prefix(item.get("prefix") or "") or "風控警示"
            px = self.px_by_code.get(_norm_code(code))
            value = ("%.2f" % px) if px else "--"
            threshold = self._cond_text(item.get("prefix") or "", item.get("value") or "")
            extra = "觸發 %d 條" % len(fired)
        else:
            atype = "風控警示"
            px = self.px_by_code.get(_norm_code(code)) if code != "-" else None
            value = ("%.2f" % px) if px else "--"
            threshold = "尚未觸發" if self.conds else "尚未加入條件"
            extra = "共 %d 個條件" % len(self.conds)
        stock_name = ""
        try:
            stock_name = _tg_mod().display_name(code)
        except Exception:
            stock_name = code
        return atype, code, value, threshold, extra, stock_name

    def _send_mobile_signal(self):
        if getattr(self, "_signal_busy", False):
            return
        self._signal_busy = True
        try:
            self.btn_mobile_signal.config(state="disabled")
        except tk.TclError:
            pass
        payload = self._mobile_payload()

        def work():
            result = {"kind": "red", "sent": False, "re_ok": False, "msg": ""}
            try:
                p = _tg_mod()
                armed, ok, _lab = p.connection_status()
                action = next_mobile_action(armed, ok)
                result["kind"] = action
                if action == "send_then_off":
                    result["sent"] = _father_bot_notify(
                        payload[0],
                        payload[1],
                        payload[2],
                        payload[3],
                        extra=payload[4],
                        stock_name=payload[5] if len(payload) > 5 else "",
                    )
                    p.set_push_enabled(False)
                else:
                    re_ok, re_msg = p.set_push_enabled(True)
                    result["re_ok"] = bool(re_ok)
                    result["msg"] = str(re_msg or "")
                    if re_ok:
                        result["sent"] = _father_bot_notify(
                            "連線測試",
                            payload[1],
                            payload[2],
                            payload[3],
                            extra="連線成功",
                            stock_name=payload[5] if len(payload) > 5 else "",
                        )
            except Exception as ex:
                result["msg"] = str(ex)
            try:
                self.after(0, lambda: self._finish_mobile_signal(payload, result))
            except tk.TclError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _finish_mobile_signal(self, payload, result):
        self._signal_busy = False
        try:
            self.btn_mobile_signal.config(state="normal")
        except tk.TclError:
            return
        self._refresh_signal_light()
        atype, code = payload[0], payload[1]
        kind = result.get("kind")
        if kind == "send_then_off":
            if result.get("sent"):
                messagebox.showinfo(
                    "行動訊號",
                    "已送出：%s／%s（推播已關閉）\n\n%s" % (atype, code, _push_detail()),
                    parent=self,
                )
            else:
                messagebox.showwarning("行動訊號", "推播已關閉。上一則未送出。\n\n%s" % _push_detail(), parent=self)
            return
        if result.get("re_ok"):
            if result.get("sent"):
                messagebox.showinfo(
                    "行動訊號",
                    "已重連，並送出測試訊息：%s\n\n%s" % (code, _push_detail()),
                    parent=self,
                )
            else:
                messagebox.showinfo("行動訊號", "已重連（測試訊息未送出）\n\n%s" % _push_detail(), parent=self)
            return
        err = result.get("msg") or "請檢查推播模組設定"
        messagebox.showerror("行動訊號", "重連失敗：\n%s\n\n可按「⚙ 推播設定」調整 Telegram／Discord。" % err, parent=self)

    def _current_code(self):
        if getattr(self, "_code_hint", False):
            return ""
        raw = (self.code_var.get() or "").strip().upper()
        for suf in (".TW", ".TWO", ".OTC", ".TSE"):
            if raw.endswith(suf):
                raw = raw[: -len(suf)]
        raw = raw.split()[-1] if raw.split() else raw
        raw = raw.strip("()（）")
        return raw

    def _set_side(self, side):
        self.side = side
        self._paint_side()
        self._paint_grid()

    def _set_cat(self, cat):
        self.cat = cat
        self._paint_cats()
        self._paint_grid()

    def _paint_side(self):
        for key, b in self.side_btns.items():
            on = key == self.side
            b.config(
                bg="#dbe7f8" if on else "#ffffff",
                fg="#1a3a6b" if on else FG,
                font=(FONT, 11, "bold") if on else (FONT, 11),
                highlightthickness=1,
                highlightbackground="#9bb6d8" if on else "#d0d5dc")

    def _paint_cats(self):
        for name, b in self.cat_btns.items():
            on = name == self.cat
            b.config(
                bg=BG_RIGHT, fg="#1a3a6b" if on else FG_MUTED,
                font=(FONT, 10, "underline") if on else (FONT, 10),
                highlightthickness=0)

    def _current_items(self):
        bag = CATALOG.get(self.cat) or {"long": EMPTY, "short": EMPTY}
        both = [("both", x) for x in bag.get("both") or ()]
        if self.side == "all":
            out = list(both)
            out.extend(("long", x) for x in bag.get("long") or ())
            out.extend(("short", x) for x in bag.get("short") or ())
            return out
        if self.side == "long":
            return both + [("long", x) for x in bag.get("long") or ()]
        return both + [("short", x) for x in bag.get("short") or ()]

    def _paint_grid(self):
        for w in self.grid_inner.winfo_children():
            w.destroy()
        items = self._current_items()
        if not items:
            tk.Label(
                self.grid_inner, text="此分類尚未提供條件", font=(FONT, 11),
                fg=FG_MUTED, bg=BG_RIGHT
            ).grid(row=0, column=0, columnspan=3, pady=40)
            return
        for i in range(3):
            self.grid_inner.grid_columnconfigure(i, weight=1, uniform="cond")
        for i, (side, spec) in enumerate(items):
            r, c = divmod(i, 3)
            label, need, prefix = spec
            key = "%s|%s|%s" % (self.cat, side, prefix)
            if side == "long":
                bg, fg = LONG_BG, LONG_FG
            elif side == "short":
                bg, fg = SHORT_BG, SHORT_FG
            else:
                bg, fg = "#ffffff", FG
            if self._pick_key == key:
                bg = PICK_BG
            b = tk.Button(
                self.grid_inner, text=label, font=(FONT, 10), fg=fg, bg=bg,
                activebackground=PICK_BG, activeforeground=fg,
                relief="solid", bd=1, wraplength=120, justify="center",
                cursor="hand2", padx=8, pady=16,
                command=lambda s=side, sp=spec, k=key: self._click_cond(s, sp, k))
            b.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
            b.bind("<MouseWheel>", self._on_grid_wheel)

    def _need_code(self):
        code = self._current_code()
        if code:
            return code
        try:
            self.px_lbl.config(text="請先在返回右邊輸入代碼（例如 2330）")
            self.code_ent.focus_set()
            if self._code_hint:
                self._code_in()
        except tk.TclError:
            pass
        return ""

    def _click_cond(self, side, spec, key):
        self._pick_key = key
        self._paint_grid()
        if not self._need_code():
            return
        label, need, prefix = spec
        if need:
            if prefix in DUAL_PREFIX:
                self._ask_dual_value(side, prefix, label)
            else:
                self._ask_value(side, prefix, label)
            return
        self._add_cond(side, prefix, "")

    def _ask_value(self, side, prefix, title):
        code = self._current_code()
        if not code:
            return
        head = title.replace("\n", "")
        dlg = tk.Toplevel(self)
        dlg.title(head)
        dlg.configure(bg="#ffffff")
        dlg.transient(self)
        dlg.resizable(False, False)
        tk.Label(
            dlg, text=head, font=(FONT, 12, "bold"),
            fg=FG, bg="#ffffff"
        ).pack(pady=(16, 4), padx=24)
        tk.Label(
            dlg, text="商品　%s" % code, font=(FONT, 11),
            fg="#1a3a6b", bg="#ffffff", anchor="w"
        ).pack(fill="x", padx=24, pady=(0, 8))
        row = tk.Frame(dlg, bg="#ffffff")
        row.pack(fill="x", padx=24, pady=8)
        tk.Label(row, text=self._plain_prefix(prefix), font=(FONT, 11), fg=FG, bg="#ffffff").pack(side="left")
        var = tk.StringVar()
        ent = tk.Entry(row, textvariable=var, font=(FONT, 12), width=14, relief="solid", bd=1)
        ent.pack(side="left", padx=8, ipady=3)
        ent.focus_set()
        btns = tk.Frame(dlg, bg="#ffffff")
        btns.pack(pady=(8, 18))

        def cancel():
            dlg.destroy()

        def ok(_e=None):
            val = (var.get() or "").strip()
            if not val:
                return
            self._add_cond(side, prefix, val)
            dlg.destroy()

        tk.Button(
            btns, text="新增", font=(FONT, 10, "bold"), fg="#ffffff", bg=BTN_OK,
            relief="flat", padx=18, pady=6, cursor="hand2", command=ok
        ).pack(side="left", padx=8)
        tk.Button(
            btns, text="取消", font=(FONT, 10, "bold"), fg="#ffffff", bg=BTN_OK,
            relief="flat", padx=18, pady=6, cursor="hand2", command=cancel
        ).pack(side="left", padx=8)
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: cancel())
        dlg.update_idletasks()
        try:
            x = self.winfo_rootx() + max(80, (self.winfo_width() - 380) // 2)
            y = self.winfo_rooty() + max(80, (self.winfo_height() - 220) // 2)
            dlg.geometry("380x220+%d+%d" % (x, y))
        except tk.TclError:
            pass
        dlg.grab_set()

    def _ask_dual_value(self, side, prefix, title):
        code = self._current_code()
        if not code:
            return
        head = title.replace("\n", "")
        dlg = tk.Toplevel(self)
        dlg.title(head)
        dlg.configure(bg="#ffffff")
        dlg.transient(self)
        dlg.resizable(False, False)
        tk.Label(
            dlg, text=head, font=(FONT, 12, "bold"),
            fg=FG, bg="#ffffff"
        ).pack(pady=(16, 4), padx=24)
        tk.Label(
            dlg, text="商品　%s（設定值1｜設定值2）" % code, font=(FONT, 11),
            fg="#1a3a6b", bg="#ffffff", anchor="w"
        ).pack(fill="x", padx=24, pady=(0, 8))
        row = tk.Frame(dlg, bg="#ffffff")
        row.pack(fill="x", padx=24, pady=8)
        v1, v2 = tk.StringVar(), tk.StringVar()
        tk.Label(row, text="設定值1", font=(FONT, 11), fg=FG, bg="#ffffff").pack(side="left")
        e1 = tk.Entry(row, textvariable=v1, font=(FONT, 12), width=8, relief="solid", bd=1)
        e1.pack(side="left", padx=6, ipady=3)
        tk.Label(row, text="設定值2", font=(FONT, 11), fg=FG, bg="#ffffff").pack(side="left", padx=(8, 0))
        e2 = tk.Entry(row, textvariable=v2, font=(FONT, 12), width=8, relief="solid", bd=1)
        e2.pack(side="left", padx=6, ipady=3)
        e1.focus_set()
        btns = tk.Frame(dlg, bg="#ffffff")
        btns.pack(pady=(8, 18))

        def cancel():
            dlg.destroy()

        def ok(_e=None):
            a, b = (v1.get() or "").strip(), (v2.get() or "").strip()
            if not a or not b:
                return
            self._add_cond(side, prefix, "%s|%s" % (a, b))
            dlg.destroy()

        tk.Button(
            btns, text="新增", font=(FONT, 10, "bold"), fg="#ffffff", bg=BTN_OK,
            relief="flat", padx=18, pady=6, cursor="hand2", command=ok
        ).pack(side="left", padx=8)
        tk.Button(
            btns, text="取消", font=(FONT, 10, "bold"), fg="#ffffff", bg=BTN_OK,
            relief="flat", padx=18, pady=6, cursor="hand2", command=cancel
        ).pack(side="left", padx=8)
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", lambda e: cancel())
        dlg.update_idletasks()
        try:
            x = self.winfo_rootx() + max(80, (self.winfo_width() - 420) // 2)
            y = self.winfo_rooty() + max(80, (self.winfo_height() - 220) // 2)
            dlg.geometry("420x220+%d+%d" % (x, y))
        except tk.TclError:
            pass
        dlg.grab_set()

    def _plain_prefix(self, prefix):
        return {
            "成交價>=": "成交價大於",
            "成交價<=": "成交價小於等於",
            "成交價向上穿越": "成交價向上穿越",
            "成交價向下跌破": "成交價向下跌破",
            "上漲>=": "上漲大於等於",
            "下跌>=": "下跌大於等於",
            "漲幅>=": "漲幅大於等於",
            "漲幅<=": "漲幅小於等於",
            "跌幅>=": "跌幅大於等於",
            "跌幅<=": "跌幅小於等於",
            "急拉": "急拉",
            "急跌": "急跌",
            "單量>=": "單量>=",
            "總量>=": "總量>=",
            "上漲且總量>=": "上漲且總量>=",
            "下跌且總量>=": "下跌且總量>=",
            "總量創N日新高": "總量創N日新高",
            "總量突破N日均量": "總量突破N日均量",
        }.get(prefix, prefix)

    def _cond_text(self, prefix, value):
        head = self._plain_prefix(prefix)
        if prefix in DUAL_PREFIX and value:
            a, b = _pair_nums(value)
            if a is not None and b is not None:
                if prefix.startswith("上漲"):
                    return "上漲>=%s%%且總量>=%s" % (_trim_num_s(a), _trim_num_s(b))
                return "下跌>=%s%%且總量>=%s" % (_trim_num_s(a), _trim_num_s(b))
        if value:
            if prefix.endswith("%") or "漲幅" in prefix or "跌幅" in prefix or prefix in ("急拉", "急跌"):
                return "%s%s%%" % (head, value) if not str(value).endswith("%") else head + str(value)
            if prefix == "總量創N日新高":
                return "總量創%s日新高" % value
            if prefix == "總量突破N日均量":
                return "總量突破%s日均量" % value
            return "%s%s" % (head, value)
        return head

    def _add_cond(self, side, prefix, value):
        code = self._current_code()
        if not code or len(self.conds) >= MAX_COND:
            return
        self.conds.append({
            "code": code, "side": side, "prefix": prefix, "value": value,
            "notify": NOTIFY_ONCE, "last_warn": None,
        })
        self._refresh_list()
        self._kick_px()

    def _del_cond(self, idx):
        if 0 <= idx < len(self.conds):
            self.conds.pop(idx)
            self._refresh_list()
            self._kick_px()

    def _refresh_list(self):
        for w in self.list_inner.winfo_children():
            w.destroy()
        self._px_lbls = []
        self.count_lbl.config(text="共 %d 個條件 (上限 %d 個)" % (len(self.conds), MAX_COND))
        if not self.conds:
            tk.Label(
                self.list_inner, text="尚未加入條件", font=(FONT, 10),
                fg=FG_MUTED, bg=BG_LEFT, anchor="w"
            ).pack(fill="x", padx=16, pady=20)
            return
        for i, item in enumerate(self.conds):
            bg = "#f6f6f6" if i % 2 == 0 else BG_LEFT
            row = tk.Frame(self.list_inner, bg=bg)
            row.pack(fill="x", padx=(8, 0))
            tk.Label(
                row, text=item.get("code") or "", font=(FONT, 11, "bold"),
                fg="#1a3a6b", bg=bg, width=6, anchor="w"
            ).pack(side="left", padx=(12, 2), pady=6)
            tk.Button(
                row, text="🗑", font=(FONT, 11), fg="#888888", bg=bg, relief="flat",
                bd=0, cursor="hand2", command=lambda n=i: self._del_cond(n)
            ).pack(side="left", padx=(2, 2), pady=6)
            tk.Label(row, text="🔔", font=(FONT, 11), fg="#3a6ea5", bg=bg).pack(side="left", padx=2)
            if item.get("side") == "long":
                fg = LONG_FG
            elif item.get("side") == "short":
                fg = SHORT_FG
            else:
                fg = FG
            lab = self._cond_text(item.get("prefix") or "", item.get("value") or "")
            tk.Label(
                row, text=lab, font=(FONT, 11), fg=fg, bg=bg, anchor="w"
            ).pack(side="left", padx=8)
            code = item.get("code") or ""
            px = self.px_by_code.get(_norm_code(code))
            px_txt = ("現價 %.2f" % px) if px else PX_PLACEHOLDER
            px_lbl = tk.Label(row, text=px_txt, font=(FONT, 9), fg="#1a3a6b" if px else FG_MUTED, bg=bg)
            px_lbl.pack(side="right", padx=(0, 8))
            self._px_lbls.append((code, px_lbl))
            nv = tk.StringVar(value=item.get("notify") or NOTIFY_ONCE)
            cb = ttk.Combobox(
                row, textvariable=nv,
                values=NOTIFY_CHOICES,
                width=14, state="readonly")
            cb.pack(side="right", padx=(0, 10), pady=6)

            def _set(n=i, v=nv):
                if 0 <= n < len(self.conds):
                    new = v.get()
                    old = self.conds[n].get("notify")
                    self.conds[n]["notify"] = new
                    if old != new:
                        self.conds[n]["last_warn"] = None

            cb.bind("<<ComboboxSelected>>", lambda e, fn=_set: fn())

    def _codes_needed(self):
        codes = []
        for item in self.conds:
            c = _norm_code(item.get("code") or "")
            if c and c not in codes:
                codes.append(c)
        cur = self._current_code()
        if cur and cur not in codes:
            codes.append(cur)
        return codes

    def _kick_px(self):
        if self._px_busy:
            return
        codes = self._codes_needed()
        if not codes:
            return
        self._px_busy = True

        def worker():
            snaps = {}
            src = ""
            for c in codes:
                snap = snap_one(c)
                if snap and snap.get("px"):
                    snaps[c] = snap
                    src = snap.get("src") or src
            self.after(0, lambda s=snaps, n=src: self._on_px(s, n))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_px(self):
        self._kick_px()
        try:
            self.after(REFRESH_MS, self._poll_px)
        except tk.TclError:
            pass

    def _on_px(self, snaps, src):
        self._px_busy = False
        now_t = time.time()
        cutoff = now_t - RUSH_SEC
        if snaps:
            for c, snap in snaps.items():
                px = snap.get("px")
                if px:
                    self.px_by_code[c] = px
                self.snap_by_code[c] = snap
                hist = self._px_hist.setdefault(c, [])
                hist.append((now_t, px))
                self._px_hist[c] = [(t, p) for t, p in hist if t >= cutoff and p]
            self.px_src = src
        self._paint_px()
        self._check_alerts()
        if snaps:
            for c, snap in snaps.items():
                if snap.get("px"):
                    self._last_px[c] = snap["px"]

    def _num_value(self, item):
        try:
            return float(str(item.get("value") or "").replace("%", "").strip())
        except (TypeError, ValueError):
            return None

    def _chg_pct(self, snap):
        px, prev = snap.get("px"), snap.get("prev")
        if not px or not prev:
            return None
        return (px - prev) / prev * 100.0

    def _window_up_pct(self, code, px):
        hist = [p for _t, p in self._px_hist.get(code) or [] if p]
        if len(hist) < 2 or not px:
            return None
        base = min(hist)
        if not base:
            return None
        return (px - base) / base * 100.0

    def _window_dn_pct(self, code, px):
        hist = [p for _t, p in self._px_hist.get(code) or [] if p]
        if len(hist) < 2 or not px:
            return None
        base = max(hist)
        if not base:
            return None
        return (base - px) / base * 100.0

    def _cond_hit(self, item):
        prefix = item.get("prefix") or ""
        if prefix in PATTERN_SKIP:
            return False
        code = _norm_code(item.get("code") or "")
        snap = self.snap_by_code.get(code)
        if not snap:
            return False
        px = snap.get("px")
        prev = snap.get("prev")
        val = self._num_value(item)
        last = self._last_px.get(code)
        if prefix == "成交價>=":
            return val is not None and px >= val
        if prefix == "成交價<=":
            return val is not None and px <= val
        if prefix == "成交價向上穿越":
            return val is not None and last is not None and last < val <= px
        if prefix == "成交價向下跌破":
            return val is not None and last is not None and last > val >= px
        if prefix == "上漲>=":
            return val is not None and prev and (px - prev) >= val
        if prefix == "下跌>=":
            return val is not None and prev and (prev - px) >= val
        if prefix == "漲幅>=":
            p = self._chg_pct(snap)
            return p is not None and val is not None and p >= val
        if prefix == "漲幅<=":
            p = self._chg_pct(snap)
            return p is not None and val is not None and p <= val
        if prefix == "跌幅>=":
            p = self._chg_pct(snap)
            return p is not None and val is not None and (-p) >= val
        if prefix == "跌幅<=":
            p = self._chg_pct(snap)
            return p is not None and val is not None and (-p) <= val
        if prefix == "開高":
            o = snap.get("open")
            return bool(o and prev and o > prev)
        if prefix == "開低":
            o = snap.get("open")
            return bool(o and prev and o < prev)
        if prefix == "成交價漲停":
            return bool(prev and px >= _limit_up(prev) - 1e-9)
        if prefix == "成交價跌停":
            return bool(prev and px <= _limit_down(prev) + 1e-9)
        if prefix == "成交價即將漲停":
            if not prev:
                return False
            up = _limit_up(prev)
            gap = (up - px) / prev * 100.0
            return 0 < gap <= NEAR_LIMIT_PCT
        if prefix == "成交價即將跌停":
            if not prev:
                return False
            dn = _limit_down(prev)
            gap = (px - dn) / prev * 100.0
            return 0 < gap <= NEAR_LIMIT_PCT
        if prefix == "急拉":
            u = self._window_up_pct(code, px)
            return val is not None and u is not None and u >= val
        if prefix == "急跌":
            d = self._window_dn_pct(code, px)
            return val is not None and d is not None and d >= val
        vol = snap.get("volume")
        last_qty = snap.get("last_qty")
        vols = snap.get("vols") or []
        if prefix == "單量>=":
            return val is not None and last_qty is not None and last_qty >= val
        if prefix == "總量>=":
            return val is not None and vol is not None and vol >= val
        if prefix == "上漲且總量>=":
            a, b = _pair_nums(item.get("value"))
            chg = self._chg_pct(snap)
            return a is not None and b is not None and chg is not None and vol is not None and chg >= a and vol >= b
        if prefix == "下跌且總量>=":
            a, b = _pair_nums(item.get("value"))
            chg = self._chg_pct(snap)
            return a is not None and b is not None and chg is not None and vol is not None and (-chg) >= a and vol >= b
        if prefix == "總量創N日新高":
            n = int(val) if val and val == val else 0
            if n < 1 or vol is None or len(vols) < n:
                return False
            window = vols[-n:]
            return vol >= max(window) - 1e-9 and (n == 1 or vol > max(window[:-1]) + 1e-9)
        if prefix == "總量突破N日均量":
            n = int(val) if val and val == val else 0
            if n < 1 or vol is None or len(vols) < n + 1:
                return False
            avg = sum(vols[-(n + 1):-1]) / float(n)
            return avg > 0 and vol >= avg
        return False

    def _check_alerts(self):
        now = datetime.now()
        fired = []
        for item in self.conds:
            if not self._cond_hit(item):
                continue
            if not _should_emit(item, now):
                continue
            _mark_emitted(item, now)
            fired.append(item)
        if fired:
            self._show_alerts(fired)

    def _show_alerts(self, items):
        lines = []
        for item in items:
            code = item.get("code") or ""
            lab = self._cond_text(item.get("prefix") or "", item.get("value") or "")
            px = self.px_by_code.get(_norm_code(code))
            px_txt = "%.2f" % px if px else "--"
            mode = item.get("notify") or NOTIFY_ONCE
            lines.append("%s　%s　現價 %s　(%s)" % (code, lab, px_txt, mode))
        win = tk.Toplevel(self)
        win.title("風控警示")
        win.configure(bg="#ffffff")
        win.transient(self)
        tk.Label(
            win, text="條件觸發", font=(FONT, 12, "bold"),
            fg=LONG_FG, bg="#ffffff"
        ).pack(pady=(14, 6), padx=20)
        tk.Label(
            win, text="\n".join(lines), font=(FONT, 11),
            fg=FG, bg="#ffffff", justify="left", anchor="w"
        ).pack(fill="x", padx=20, pady=(0, 8))
        tk.Button(
            win, text="確定", font=(FONT, 10, "bold"), fg="#ffffff", bg=BTN_OK,
            relief="flat", padx=18, pady=6, cursor="hand2", command=win.destroy
        ).pack(pady=(4, 14))
        win.update_idletasks()
        try:
            x = self.winfo_rootx() + max(40, (self.winfo_width() - 420) // 2)
            y = self.winfo_rooty() + max(40, (self.winfo_height() - 180) // 2)
            win.geometry("+%d+%d" % (x, y))
        except tk.TclError:
            pass

    def _fmt_row_px(self, code):
        px = self.px_by_code.get(_norm_code(code))
        if px:
            return "現價 %.2f" % px, "#1a3a6b"
        return PX_PLACEHOLDER, FG_MUTED

    def _paint_px(self):
        cur = self._current_code()
        px, _fg = self._fmt_row_px(cur) if cur else (PX_PLACEHOLDER, FG_MUTED)
        tag = ("　%s" % self.px_src) if self.px_src and cur and self.px_by_code.get(_norm_code(cur)) else ""
        try:
            if cur and self.px_by_code.get(_norm_code(cur)):
                self.px_lbl.config(text="%s　%s%s" % (px, cur, tag), fg="#1a3a6b")
            elif cur:
                self.px_lbl.config(text="%s　%s" % (PX_PLACEHOLDER, cur), fg=FG_MUTED)
            else:
                self.px_lbl.config(text=PX_PLACEHOLDER, fg=FG_MUTED)
        except tk.TclError:
            pass
        for code, lbl in self._px_lbls:
            txt, fg = self._fmt_row_px(code)
            try:
                lbl.config(text=txt, fg=fg)
            except tk.TclError:
                pass


def _run():
    RiskApp().mainloop()


def _sandbox_demo():
    root_app = RiskApp()
    root_app.withdraw()
    root_app.update()
    try:
        assert "價格" in CATALOG and "量能" in CATALOG and "關鍵價格" in CATALOG
        assert CATALOG["關鍵價格"]["long"] == KEY_LONG
        root_app.side = "long"
        root_app.cat = "價格"
        root_app._paint_grid()
        root_app.update()
        assert len(root_app._current_items()) >= 1
        print("OK（風控警示沙盒：正式版目錄與多方價格條件網格）")
    finally:
        try:
            root_app.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    if "--sandbox-demo" in sys.argv:
        _sandbox_demo()
    elif "--selftest" in sys.argv:
        assert len(CATS) == 7
        print("open_risk_window selftest OK")
    else:
        _run()
