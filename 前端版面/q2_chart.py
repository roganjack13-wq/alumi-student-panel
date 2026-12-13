# -*- coding: utf-8 -*-
"""
Q2／研究室圖表（學員版）：TradingView Lightweight Charts 離線元件。
- 不串接 TradingView／Gemini／任何官方 API key
- 資料來自 mock_data 模擬 K 線；週K 由日K 合成後一次灌進元件
- 日／週切換在元件內 __q2SetKind，不換一組假資料重畫 Canvas
"""
import time
import json
import os
import random
from datetime import datetime, timedelta

UP = "#ff4444"
DOWN = "#0ecb81"
BG = "#0b0e17"
KINDS = {"day": "日線", "week": "週線", "min": "分K", "month": "月K"}
Q2_INTERVALS = ("day", "week", "min", "dual", "month")
MA_PERIODS = (10, 22, 67)

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib",
                    "lightweight-charts.standalone.production.js")


def keep_q2_interval(current):
    key = (current or "").strip()
    if key in Q2_INTERVALS:
        return key
    return "day"


def next_paint_token(host, attr="_q2_paint_token"):
    n = int(getattr(host, attr, 0) or 0) + 1
    setattr(host, attr, n)
    return n


def paint_token_ok(host, token, attr="_q2_paint_token"):
    return token == getattr(host, attr, None)


def _seed_of(symbol, kind):
    return sum(ord(c) for c in str(symbol or "2330")) + {"day": 11, "week": 22, "min": 33, "month": 44}.get(kind, 0)


def _walk(n, last, vol_pct, seed):
    rnd = random.Random(seed)
    closes = [last]
    for _ in range(n - 1):
        closes.append(closes[-1] / (1 + rnd.gauss(0.0004, vol_pct)))
    closes.reverse()
    out = []
    prev = closes[0] * (1 - 0.002)
    for c in closes:
        o = prev * (1 + rnd.gauss(0, vol_pct * 0.3))
        hi = max(o, c) * (1 + abs(rnd.gauss(0, vol_pct * 0.5)))
        lo = min(o, c) * (1 - abs(rnd.gauss(0, vol_pct * 0.5)))
        v = int(rnd.uniform(0.6, 1.6) * 40_000_000)
        out.append((o, hi, lo, c, v))
        prev = c
    return out


def gen_bars(kind, symbol="2330", today=None):
    today = today or datetime.now()
    seed = _seed_of(symbol, kind)
    last = 100.0 + (seed % 900)
    if kind == "day":
        n, vp = 260, 0.022
        d, times = today.date(), []
        while len(times) < n:
            if d.weekday() < 5:
                times.append(d.isoformat())
            d -= timedelta(days=1)
        times.reverse()
    elif kind == "week":
        n, vp = 120, 0.048
        d = today.date() - timedelta(days=today.date().weekday())
        times = [(d - timedelta(weeks=i)).isoformat() for i in range(n)][::-1]
    else:
        n_days, per_day, vp = 3, 78, 0.0028
        d, days = today.date(), []
        while len(days) < n_days:
            if d.weekday() < 5:
                days.append(d)
            d -= timedelta(days=1)
        days.reverse()
        times = []
        for day in days:
            t0 = datetime(day.year, day.month, day.day, 9, 30)
            for i in range(per_day):
                dt = t0 + timedelta(minutes=5 * i)
                times.append(int((dt - datetime(1970, 1, 1)).total_seconds()))
        n = len(times)
    rows = _walk(n, last, vp, seed)
    return [dict(time=t, open=round(o, 2), high=round(h, 2), low=round(l, 2),
                 close=round(c, 2), value=v)
            for t, (o, h, l, c, v) in zip(times, rows)]


def week_bars_from_day(bars):
    groups, order = {}, []
    for b in bars or []:
        t = str(b.get("time") or "")[:10]
        if len(t) < 10:
            continue
        try:
            d = datetime.strptime(t, "%Y-%m-%d").date()
        except ValueError:
            continue
        monday = (d - timedelta(days=d.weekday())).isoformat()
        if monday not in groups:
            order.append(monday)
            groups[monday] = []
        groups[monday].append(b)
    out = []
    for key in order:
        bucket = groups[key]
        out.append(dict(
            time=key,
            open=bucket[0]["open"],
            high=max(x["high"] for x in bucket),
            low=min(x["low"] for x in bucket),
            close=bucket[-1]["close"],
            value=sum(float(x.get("value") or x.get("volume") or 0) for x in bucket),
        ))
    return out


def month_bars_from_day(bars):
    groups, order = {}, []
    for b in bars or []:
        t = str(b.get("time") or "")
        if len(t) < 7:
            continue
        key = t[:7]
        if key not in groups:
            order.append(key)
            groups[key] = []
        groups[key].append(b)
    out = []
    for key in order:
        bucket = groups[key]
        out.append(dict(
            time=key + "-01",
            open=bucket[0]["open"], high=max(x["high"] for x in bucket),
            low=min(x["low"] for x in bucket), close=bucket[-1]["close"],
            value=sum(float(x.get("value") or x.get("volume") or 0) for x in bucket)))
    return out


def live_bars(kind, rows, symbol=None):
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        o = r.get("open", r.get("o"))
        h = r.get("high", r.get("h"))
        lo = r.get("low", r.get("l"))
        c = r.get("close", r.get("c"))
        v = r.get("value", r.get("volume", r.get("v") or 0))
        t = r.get("time", r.get("t"))
        if None in (o, h, lo, c, t):
            continue
        out.append(dict(time=t, open=float(o), high=float(h), low=float(lo),
                        close=float(c), value=float(v or 0)))
    return out


def _from_mock_data(symbol):
    """資料來源：mock_data 模擬日K；失敗則退回 gen_bars。"""
    try:
        import mock_data
        raw = mock_data.generate_mock_bars(str(symbol or "2330"), count=260, interval="day")
        day = live_bars("day", raw, symbol)
        real = getattr(mock_data, "REAL_MODE", False)
        if len(day) >= 20 or (real and day):
            mins = live_bars("min", mock_data.generate_mock_bars(symbol, count=234, interval="min"), symbol)
            if not mins and not real:          # 真實模式拿不到分 K 就留空，不補假資料
                mins = gen_bars("min", symbol)
            return day, mins
    except Exception:
        pass
    return gen_bars("day", symbol), gen_bars("min", symbol)


def _real_mode():
    try:
        import mock_data
        return bool(getattr(mock_data, "REAL_MODE", False))
    except Exception:
        return False


def mock_pack(symbol):
    day, mins = _from_mock_data(symbol)
    return {
        "symbol": symbol,
        "source": "mock_data",
        "real": _real_mode(),
        "day": day,
        "week": week_bars_from_day(day),
        "min": mins,
        "month": month_bars_from_day(day),
        "1": mins,
        "5": mins,
    }


def bars_for_kind(pack, kind, minutes=1):
    kind = keep_q2_interval(kind) if kind != "month" else "month"
    if not pack:
        return []
    if kind == "week":
        return pack.get("week") or week_bars_from_day(pack.get("day") or [])
    if kind == "min":
        return pack.get("min") or pack.get(str(int(minutes))) or []
    if kind == "month":
        return pack.get("month") or month_bars_from_day(pack.get("day") or [])
    return pack.get("day") or []


class ChartFetcher:
    def __init__(self, on_pack=None):
        self._cache = {}
        self.on_pack = on_pack

    def cached(self, symbol):
        pack = self._cache.get(str(symbol or ""))
        # 真實模式：分 K 還在等群益中樞時，不要永久快取空的分 K
        if pack and pack.get("real") and not pack.get("min") and time.time() - pack.get("_ts", 0) > 15:
            self._cache.pop(str(symbol or ""), None)
            return None
        return pack

    def loading(self, symbol):
        return str(symbol or "") in getattr(self, "_loading", set())

    def submit(self, symbol, force=False):
        sym = str(symbol or "2330")
        if not force and sym in self._cache:
            return False
        if _real_mode():
            # 真實模式：群益CFD／群益回補可能要十幾秒，放背景抓，畫面不卡；呼叫端看 loading() 再重畫
            self._loading = getattr(self, "_loading", set())
            if sym in self._loading:
                return False
            self._loading.add(sym)
            import threading

            def work():
                try:
                    self._store(sym, mock_pack(sym))
                finally:
                    self._loading.discard(sym)
            threading.Thread(target=work, daemon=True).start()
            return True
        self._store(sym, mock_pack(sym))
        return True

    def _store(self, sym, pack):
        pack["_ts"] = time.time()
        self._cache[sym] = pack
        if self.on_pack:
            try:
                self.on_pack(sym, pack)
            except Exception:
                pass
        return True

    def inflight(self):
        return None

    def poll(self):
        return None


def last_close(pack):
    day = (pack or {}).get("day") or []
    if not day:
        return None
    return float(day[-1]["close"])


def lib_js():
    with open(_LIB, encoding="utf-8") as fh:
        return fh.read()


def _series_payload(bars):
    candles, vols = [], []
    for b in bars or []:
        candles.append({k: b[k] for k in ("time", "open", "high", "low", "close")})
        color = (UP if b["close"] >= b["open"] else DOWN) + "66"
        vols.append({"time": b["time"], "value": float(b.get("value") or b.get("volume") or 0), "color": color})
    return {"c": candles, "v": vols}


# 雙週期：左右兩格各自的週期（使用者在戰情室選，存 q2_dual.json）
DUAL_KINDS = (("min", "5分K"), ("day", "日線"), ("week", "週線"), ("month", "月K"))
_DUAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "q2_dual.json")


def get_dual():
    try:
        with open(_DUAL_FILE, encoding="utf-8") as fh:
            d = json.load(fh)
        ok = [k for k, _ in DUAL_KINDS]
        if isinstance(d, list) and len(d) == 2 and all(x in ok for x in d):
            return d
    except Exception:
        pass
    return ["day", "week"]


def set_dual(left, right):
    d = [left, right]
    try:
        with open(_DUAL_FILE, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
    except Exception:
        pass
    return d


def set_dual_js(left, right):
    return "window.__q2SetDual(%s);" % json.dumps([left, right])


def pack_to_js(pack):
    data = {}
    for k in ("day", "week", "min", "month"):
        data[k] = _series_payload(bars_for_kind(pack, k))
    return data


def set_kind_js(kind):
    return "window.__q2SetKind(%s);" % json.dumps(keep_q2_interval(kind))


def load_pack_js(pack, kind, symbol):
    payload = {
        "symbol": str(symbol or ""),
        "kind": keep_q2_interval(kind),
        "data": pack_to_js(pack),
        "last": last_close(pack) or 0,
        "dual": get_dual(),
    }
    return "window.__q2LoadPack(%s);" % json.dumps(payload, ensure_ascii=False)


def eval_webview_js(web, js, cb=None, sync=None):
    if web is None or not js:
        return False
    if sync is None:
        sync = cb is None
    try:
        if cb is not None:
            web.evaluate_js(js, cb)
        else:
            web.evaluate_js(js)
        return True
    except TypeError:
        if not sync:
            return False
        try:
            web.evaluate_js(js, None)
            return True
        except Exception:
            return False
    except Exception:
        return False


def bind_webview_loaded(web, on_ready):
    if web is None or getattr(web, "_q2_ready_bound", False) or on_ready is None:
        return False
    loaded = getattr(web, "loaded", None)
    if loaded is None:
        return False
    try:
        web.loaded += on_ready
        web._q2_ready_bound = True
        return True
    except Exception:
        return False


def push_html(web, html):
    if web is None or not html:
        return False
    core = getattr(web, "core", None)
    if core is not None:
        try:
            core.NavigateToString(html)
            return True
        except Exception:
            pass
    for name in ("load_html", "navigate_to_string", "load_html_string"):
        fn = getattr(web, name, None)
        if callable(fn):
            try:
                fn(html)
                return True
            except Exception:
                continue
    return False


_PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>
html,body{margin:0;height:100%;background:__BG__;overflow:hidden;font-family:'Microsoft JhengHei',sans-serif}
#bar{position:absolute;left:0;right:0;top:0;height:28px;display:flex;align-items:center;gap:4px;padding-left:8px;z-index:6}
#bar .sym{color:#e2e8f0;font-weight:bold;font-size:12px;margin-right:6px}
#bar button{font:bold 12px 'Microsoft JhengHei',sans-serif;border:0;padding:2px 10px;cursor:pointer;background:#1a2234;color:#8b95a7}
#bar button.on{background:#26324d;color:#fff}
#bar .note{color:#8b95a7;font-size:11px;margin-left:8px}
#single{position:absolute;left:0;right:0;top:28px;bottom:0}
#dual{display:none;position:absolute;left:0;right:0;top:28px;bottom:0}
#d0,#d1{position:absolute;top:0;bottom:0}
#d0{left:0;width:60%}
#d1{left:60%;width:40%;border-left:2px solid #242b3d}
.plab{position:absolute;left:8px;top:4px;z-index:5;color:#e2e8f0;font-size:12px;font-weight:bold;background:#161d2bcc;padding:1px 8px;border-radius:3px}
</style></head><body>
<div id="bar"></div>
<div id="single"></div>
<div id="dual"><div id="d0"></div><div id="d1"></div><div class="plab" id="l0"></div><div class="plab" id="l1" style="left:calc(60% + 8px)"></div></div>
<script>__LIB__</script>
<script>
const UP='__UP__', DOWN='__DOWN__', BG='__BG__';
let PACK = __DATA__;
let SYMBOL = '__SYMBOL__';
let LAST = __LAST__;
let KIND = '__KIND__';
let DUAL = __DUAL__;
const NAMES = {day:'日線', week:'週線', month:'月K', min:'分K', dual:'雙週期'};
const PNAMES = {day:'日線', week:'週線', month:'月K', min:'5分K'};
function opt() {
  return {
    autoSize: true,
    layout: { background: { color: BG }, textColor: '#8b95a7', fontFamily: 'Microsoft JhengHei' },
    grid: { vertLines: { color: '#1b2234' }, horzLines: { color: '#1b2234' } },
    rightPriceScale: { borderColor: '#242b3d' },
    timeScale: { borderColor: '#242b3d', secondsVisible: false, rightOffset: 6 },
    crosshair: { mode: 0 }
  };
}
function addCandle(chart) {
  const s = chart.addCandlestickSeries({
    upColor: UP, downColor: DOWN, borderUpColor: UP, borderDownColor: DOWN,
    wickUpColor: UP, wickDownColor: DOWN });
  const v = chart.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: '' });
  v.priceScale().applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
  return {chart: chart, series: s, vol: v};
}
function apply(host, k) {
  const d = PACK[k] || PACK.day;
  host.series.setData((d && d.c) || []);
  host.vol.setData((d && d.v) || []);
  try { host.chart.timeScale().fitContent(); } catch (e) {}
}
const single = addCandle(LightweightCharts.createChart(document.getElementById('single'), opt()));
const dual0 = addCandle(LightweightCharts.createChart(document.getElementById('d0'), opt()));
const dual1 = addCandle(LightweightCharts.createChart(document.getElementById('d1'), opt()));
const bar = document.getElementById('bar');
const symEl = document.createElement('span'); symEl.className = 'sym'; bar.appendChild(symEl);
const btns = {};
['day','week','month','min','dual'].forEach(function (k) {
  const b = document.createElement('button');
  b.textContent = NAMES[k];
  b.onclick = function () { window.__q2SetKind(k); };
  bar.appendChild(b); btns[k] = b;
});
const note = document.createElement('span'); note.className = 'note';
note.textContent = 'mock　週K由日K合成　元件內切換';
bar.appendChild(note);
function paintBtns(k) {
  Object.keys(btns).forEach(function (x) { btns[x].className = (x === k ? 'on' : ''); });
  symEl.textContent = SYMBOL || '';
}
function showDual(on) {
  document.getElementById('dual').style.display = on ? 'block' : 'none';
  document.getElementById('single').style.display = on ? 'none' : 'block';
}
window.__q2SetKind = function (k) {
  KIND = (k === 'week' || k === 'min' || k === 'dual' || k === 'month') ? k : 'day';
  window.__q2kind = KIND;
  paintBtns(KIND);
  if (KIND === 'dual') {
    showDual(true);
    apply(dual0, DUAL[0]);
    apply(dual1, DUAL[1]);
    document.getElementById('l0').textContent = PNAMES[DUAL[0]] || DUAL[0];
    document.getElementById('l1').textContent = PNAMES[DUAL[1]] || DUAL[1];
    return true;
  }
  showDual(false);
  apply(single, KIND);
  return true;
};
window.__q2LoadPack = function (payload) {
  if (!payload) return false;
  if (payload.data) PACK = payload.data;
  if (payload.symbol) SYMBOL = payload.symbol;
  if (payload.last != null) LAST = payload.last;
  if (payload.dual) DUAL = payload.dual;
  return window.__q2SetKind(payload.kind || KIND);
};
window.__q2SetDual = function (d) {
  if (d && d.length === 2) DUAL = d;
  return window.__q2SetKind('dual');
};
window.__q2kind = KIND;
paintBtns(KIND);
window.__q2SetKind(KIND);
</script></body></html>"""


def build_html(pack, kind="day", symbol="2330"):
    """一次灌入 day／week／min；切換只呼叫頁內 __q2SetKind。不含任何 API key。"""
    kind = keep_q2_interval(kind)
    data = pack_to_js(pack)
    html = (_PAGE
            .replace("__LIB__", lib_js())
            .replace("__DATA__", json.dumps(data, ensure_ascii=False))
            .replace("__BG__", BG)
            .replace("__UP__", UP)
            .replace("__DOWN__", DOWN)
            .replace("__SYMBOL__", str(symbol or ""))
            .replace("__KIND__", kind)
            .replace("__DUAL__", json.dumps(get_dual()))
            .replace("__LAST__", str(last_close(pack) or 0)))
    return html


def uses_tradingview_component(html):
    return bool(html) and "LightweightCharts.createChart" in html and "__q2SetKind" in html


def interval_switch_is_in_component(html):
    return bool(html) and "window.__q2SetKind" in html and "series.setData" in html


if __name__ == "__main__":
    import sys
    pack = mock_pack("2330")
    week = pack["week"]
    assert pack.get("source") == "mock_data"
    assert len(pack["day"]) >= 50
    assert len(week) < len(pack["day"])
    w2 = week_bars_from_day(pack["day"])
    assert [b["time"] for b in w2] == [b["time"] for b in week]
    d = datetime.strptime(week[0]["time"][:10], "%Y-%m-%d")
    assert d.weekday() == 0
    html = build_html(pack, "day", "2330")
    assert uses_tradingview_component(html)
    assert interval_switch_is_in_component(html)
    assert "api_key" not in html.lower()
    assert "YOUR_API_KEY" not in html
    assert "__q2SetKind" in set_kind_js("week") and "week" in set_kind_js("week")
    assert "createChart" in html
    print("q2_chart selftest OK（日K %d 根，週K 合成 %d 根，TradingView 元件內切換）" % (
        len(pack["day"]), len(week)))
    if "--sandbox-demo" in sys.argv:
        print("OK（q2_chart TradingView sandbox）")
