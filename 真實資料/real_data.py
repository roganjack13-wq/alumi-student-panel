# -*- coding: utf-8 -*-
"""
真實資料橋接（唯讀）：把學員版骨架的模擬資料換成
  - 雪鴞：本機每日匯出的 parquet（台股／美股日 K、股票名稱）→ 不用再登入，秒開
  - 群益：skcom_bot 的 K 線同步檔（台指期 1 分 K）＋「行情中樞」代抓個股 5 分 K
只讀資料，不登入下單、不碰帳密。開啟方式：用「登入連接_真實資料.bat」啟動（會設 ALUMI_REAL=1）。

群益一次只能開一條行情連線，所以這裡不自己登入群益，而是沿用 skcom_bot 的中樞：
  盤中 → 新高監控（alert_newhigh --hub）每幾秒處理請求
  盤後 → 沒有其他國內行情程式時開 hub_worker.py，處理完就結束
  下單時段（平日 22:30～23:30）不送請求、不開程式
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
CFG_PATH = Path(__file__).with_name("設定.json")
_DEFAULT = {
    "owl_msmp": str(HOME / "Downloads" / "AI講座" / "AI 老墨課程(收費)" / "雪鴞資料包_20260912" / "學員包" / "data_export" / "msmp"),
    "skcom_bot": str(HOME / "Downloads" / "交易策略" / "群益API串接" / "skcom_bot"),
    "hub_python": "python",
    # 面板帳密登入用
    "skcom_python": os.path.join(sys.base_prefix, "python.exe"),   # 系統 Python（有 comtypes、pywin32）
    "skcom_dll": r"C:/SKCOM/x64/SKCOM.dll",
    "cfd_bot": str(HOME / "Downloads" / "群益CFD API" / "cfd_bot"),               # 群益CFD（TE API）設定與 DLL
    "owl_home": str(HOME / "Downloads" / "AI講座" / "AI 老墨課程(收費)" / "雪鴞資料包_正式版"),
    "owl_python": str(HOME / "Downloads" / "AI講座" / "AI 老墨課程(收費)" / "雪鴞資料包_正式版" / ".venv" / "Scripts" / "python.exe"),
}


def _cfg():
    c = dict(_DEFAULT)
    try:
        c.update(json.loads(CFG_PATH.read_text("utf-8")))
    except (OSError, ValueError):
        pass
    return c


CFG = _cfg()
MSMP = Path(CFG["owl_msmp"])
SKBOT = Path(CFG["skcom_bot"])
HUB = SKBOT / "data" / "hub"
FUT_CSV = {"TX00": "TX00_1min.csv", "TXF": "TX00_1min.csv", "MTX00": "MTX00_1min.csv", "MTX": "MTX00_1min.csv",
           "TM0000": "TM0000_1min.csv", "TMF": "TM0000_1min.csv"}
FUT_NAME = {"TX00": "台指期近月", "MTX00": "小台指近月", "TM0000": "微台指近月"}

_cache = {}


def enabled():
    return os.environ.get("ALUMI_REAL") == "1"


def _pd():
    import pandas as pd  # 只有 .venv 有裝
    return pd


# ---------------------------------------------------------------- 代號
def classify(code):
    s = (code or "").strip().upper()
    if s.startswith("FUT:"):
        s = s[4:]
    if s in FUT_CSV:
        return "fut", {"TXF": "TX00", "MTX": "MTX00", "TMF": "TM0000"}.get(s, s)
    import re
    if re.fullmatch(r"[A-Z]{2,3}F?\d{2}|[A-Z]{2,3}\d{4}", s) and not s[:1].isdigit():
        return "fut", s                   # 群益期貨商品代碼（例如 KUF12、TX12、TM0000）
    if s.endswith(".CFD"):
        return "us", s[:-4]
    if s.startswith("CFD:"):
        return "us", s[4:]
    for suf in (".TW", ".TWO"):
        if s.endswith(suf):
            return "tw", s[: -len(suf)]
    if s[:1].isdigit():
        return "tw", s
    return "us", s


# ---------------------------------------------------------------- 雪鴞（本機 parquet）
def _owl(market, field):
    key = ("owl", market, field)
    if key not in _cache:
        try:
            _cache[key] = _pd().read_parquet(MSMP / market / "日_K" / (field + ".parquet"))
        except Exception as exc:  # noqa: BLE001  檔案損壞／寫到一半：記一次，之後不再重讀
            _cache[key] = exc
            if market == "us":   # 本機美股匯出 12/4 起停更、Low 檔損壞；試用帳號沒有美股，無法重抓
                if not _cache.get("us_off"):
                    _cache["us_off"] = True
                    print("[真實資料] 本機雪鴞美股資料無法使用（%s 檔損壞，且帳號沒有美股權限），美股標的不顯示資料。"
                          % field, file=sys.stderr)
            else:
                print("[真實資料] 雪鴞 %s/日_K/%s 讀不到：%s" % (market, field, exc), file=sys.stderr)
    v = _cache[key]
    if isinstance(v, Exception):
        raise RuntimeError("雪鴞 %s/日_K/%s 檔案無法讀取" % (market, field))
    return v


def owl_ready():
    p = MSMP / "tw" / "日_K" / "Close.parquet"
    if not p.is_file():
        return False, "找不到雪鴞本機資料：%s" % p
    c = _owl("tw", "Close")
    try:
        _owl("us", "Low")
        us_last = str(_owl("us", "Close").index[-1].date())
    except Exception:  # noqa: BLE001
        us_last = "讀不到（本機美股檔案損壞，美股維持示範資料）"
    return True, "台股最新 %s（%d 檔）、美股最新 %s" % (c.index[-1].date(), c.shape[1], us_last)


def names():
    if "names" not in _cache:
        d = {}
        try:
            info = _pd().read_parquet(MSMP / "tw" / "INFO.parquet")
            d = dict(zip(info["股票代號"].astype(str), info["股票名稱"].astype(str)))
        except Exception:  # noqa: BLE001
            pass
        try:  # 群益期貨商品檔（skcom_bot 匯出）：下單代碼 → 名稱
            import csv
            with open(SKBOT / "data" / "futures_list.csv", encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    if "/" not in r.get("order_code", ""):
                        d.setdefault(r["order_code"], r["name"])
        except Exception:  # noqa: BLE001
            pass
        d.update(FUT_NAME)
        _cache["names"] = d
    return _cache["names"]


def resolve_symbol(text):
    """使用者輸入（代號或中文名，例如「廣豐」「台積電」「1416.TW」）→ 代號；找不到就原樣回傳。"""
    t = str(text or "").strip().upper().replace(".TWO", "").replace(".TW", "")
    if not t:
        return t
    n = names()
    if t in n:
        return t
    hits = [k for k, v in n.items() if v.strip().upper() == t]          # 名稱完全相同
    if not hits:
        hits = [k for k, v in n.items() if t in v.strip().upper()]      # 名稱包含（例如「台積」）
    if hits:
        hits.sort(key=lambda k: (not k.isdigit(), len(n[k]), k))        # 台股數字代號、名稱最短的優先
        return hits[0]
    return t


def _owl_daily(market, sym, count):
    pd = _pd()
    cols = {}
    for f in ("Open", "High", "Low", "Close", "Volume"):
        df = _owl(market, f)
        if sym not in df.columns:
            return []
        cols[f] = df[sym]
    d = pd.DataFrame(cols).dropna(subset=["Open", "High", "Low", "Close"]).tail(count)
    return [dict(time=str(i.date()), open=float(r.Open), high=float(r.High), low=float(r.Low),
                 close=float(r.Close), volume=float(r.Volume or 0), value=float(r.Volume or 0))
            for i, r in d.iterrows()]


# ---------------------------------------------------------------- 群益（skcom_bot 同步檔）
def _fut_min(code):
    key = ("fut", code)
    path = SKBOT / "data" / FUT_CSV[code]
    mt = path.stat().st_mtime
    if key not in _cache or _cache[key][0] != mt:
        pd = _pd()
        df = pd.read_csv(path, encoding="utf-8-sig", parse_dates=["datetime"])
        # 群益 K 棒時間是「結束時間」；日盤 08:46～13:45
        t = df["datetime"].dt.time
        df = df[(t >= dt.time(8, 46)) & (t <= dt.time(13, 45))].copy()
        df["start"] = df["datetime"] - pd.Timedelta(minutes=1)
        _cache[key] = (mt, df)
    return _cache[key][1]


def _fut_daily(code, count):
    df = _fut_min(code)
    g = df.groupby(df["datetime"].dt.date).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                               close=("close", "last"), volume=("volume", "sum")).tail(count)
    return [dict(time=str(d), open=float(r.open), high=float(r.high), low=float(r.low), close=float(r.close),
                 volume=float(r.volume), value=float(r.volume)) for d, r in g.iterrows()]


def _epoch(ts):
    """當地時間當作 UTC 秒數（跟骨架、股期看盤儀表板同一慣例，圖上顯示台灣時間）。"""
    return int((ts - dt.datetime(1970, 1, 1)).total_seconds())


def _fut_minutes(code, days=3):
    df = _fut_min(code)
    dates = sorted(set(df["datetime"].dt.date))[-days:]
    d = df[df["datetime"].dt.date.isin(dates)]
    return [dict(time=_epoch(r.start.to_pydatetime()), open=float(r.open), high=float(r.high), low=float(r.low),
                 close=float(r.close), volume=float(r.volume), value=float(r.volume)) for r in d.itertuples()]


def skcom_ready():
    if not (SKBOT / "skcom_base.py").is_file():
        return False, "找不到 skcom_bot：%s" % SKBOT
    msgs = []
    p = SKBOT / "data" / "TX00_1min.csv"
    if p.is_file():
        msgs.append("台指期 1 分 K 同步到 %s" % dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m/%d %H:%M"))
    msgs.append("行情中樞：" + ("新高監控在線" if hub_alive() else "離線（盤後會自動開 hub_worker 代抓）"))
    return True, "；".join(msgs)


# ---------------------------------------------------------------- 群益行情中樞（個股分 K）
def in_order_window(now=None):
    now = now or dt.datetime.now()
    return now.weekday() < 5 and dt.time(22, 30) <= now.time() < dt.time(23, 30)


def hub_alive():
    try:
        d = json.loads((HUB / "heartbeat.json").read_text("utf-8"))
        return time.time() - float(d.get("ts", 0)) < 90
    except (OSError, ValueError):
        return False


def _busy_by_other():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                            "Get-CimInstance Win32_Process -Filter \"name like 'python%'\" | "
                            "ForEach-Object { $_.CommandLine }"],
                           capture_output=True, timeout=20, creationflags=0x08000000)
        out = (r.stdout or b"").decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return True
    if not out.strip():
        return True
    busy = ("alert_newhigh.py", "kline_sync.py", "kline_export.py", "hub_worker.py", "qmd_export.py",
            "newhigh_study.py", "dashboard_build.py", "tquote_backfill.py", "oo_backfill_day.py")
    return any(n in out for n in busy)


def _maybe_spawn_worker():
    now = dt.datetime.now()
    worker = SKBOT / "hub_worker.py"
    if not worker.is_file() or in_order_window(now) or hub_alive():
        return
    if now.weekday() < 5 and dt.time(7, 30) <= now.time() < dt.time(13, 50):
        return  # 盤中交給新高監控
    last = _cache.get("spawn", 0)
    if time.time() - last < 120 or _busy_by_other():
        return
    _cache["spawn"] = time.time()
    env = dict(os.environ, PYTHONUTF8="1")
    for k in ("ALUMI_REAL", "VIRTUAL_ENV", "PYTHONHOME"):
        env.pop(k, None)
    subprocess.Popen([CFG["hub_python"], str(worker)], cwd=str(SKBOT), env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)


def request_minutes(code, minutes=5, days=6):
    """把分 K 請求丟給群益中樞（檔案）。下單時段不送。"""
    if in_order_window() or not SKBOT.is_dir():
        return False
    req = HUB / "requests"
    req.mkdir(parents=True, exist_ok=True)
    p = req / ("kline_%s_%d.json" % (code, minutes))
    if p.exists() and time.time() - p.stat().st_mtime < 60:
        return True
    end = dt.date.today()
    start = end - dt.timedelta(days=days + 4)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"kind": "kline", "code": code, "minutes": minutes, "start": start.strftime("%Y%m%d"),
                               "end": end.strftime("%Y%m%d"), "ts": time.time()}), "utf-8")
    os.replace(tmp, p)
    _maybe_spawn_worker()
    return True


def _hub_minutes(code, minutes=5):
    p = HUB / "results" / ("kline_%s_%d.json" % (code, minutes))
    try:
        d = json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        d = None
    fresh = False
    if d and d.get("bars") and not d.get("error"):
        fetched = dt.datetime.fromtimestamp(float(d.get("ts", 0)))
        now = dt.datetime.now()
        fresh = fetched.date() == now.date() and (now.time() < dt.time(13, 46) or fetched.time() >= dt.time(13, 46))
        if now.weekday() >= 5:
            fresh = (now - fetched).days < 3
    if not fresh:
        request_minutes(code, minutes)
    if not d or not d.get("bars"):
        return []
    out = []
    for t, o, h, l, c, v in d["bars"]:
        ts = dt.datetime.strptime(t, "%Y-%m-%d %H:%M")
        out.append(dict(time=_epoch(ts), open=float(o), high=float(h), low=float(l), close=float(c),
                        volume=float(v), value=float(v)))
    return out


# ---------------------------------------------------------------- 面板登入（資料中繼）
def _from_bridge(kind, sym, interval, count):
    """登入頁用面板帳密登入後，戰情室／研究室透過本機中繼拿群益／雪鴞的即時查詢結果。"""
    b = os.environ.get("ALUMI_BRIDGE", "")
    if not b or ":" not in b:
        return None
    import urllib.parse
    import urllib.request
    port, token = b.split(":", 1)
    key = ("bridge", kind, sym, interval, count)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < (60 if interval == "min" else 600):
        return hit[1]
    url = "http://127.0.0.1:%s/bars?%s" % (port, urllib.parse.urlencode(
        {"kind": kind, "sym": sym, "interval": interval, "count": count}))
    try:
        req = urllib.request.Request(url, headers={"X-Alumi": token})
        with urllib.request.urlopen(req, timeout=150) as r:
            rows = json.loads(r.read().decode("utf-8")).get("bars")
    except Exception as exc:  # noqa: BLE001
        print("[真實資料] 中繼查詢失敗：%s" % exc, file=sys.stderr)
        return None
    if not rows:
        return None
    out = []
    for t, o, h, l, c, v in rows:
        if interval == "day":
            tt = str(t)[:10]
        else:
            tt = _epoch(dt.datetime.strptime(t, "%Y-%m-%d %H:%M"))
        out.append(dict(time=tt, open=float(o), high=float(h), low=float(l), close=float(c),
                        volume=float(v), value=float(v)))
    _cache[key] = (time.time(), out)
    return out


def bridge():
    import bridge as _b
    return _b.get(CFG)


def login_skcom(user, pwd):
    """面板的身分證字號／密碼 → 真的登入群益（國內行情，唯讀）。"""
    if in_order_window():
        return False, "下單時段（平日 22:30～23:30）不開新的群益連線，請 23:30 後再連"
    if _busy_by_other():
        return False, "已有其他群益國內行情程式在跑（例如新高監控／K 線同步），同時登入會互踢（3030）。請等它結束再連，或帳密留空改走行情中樞"
    if not os.path.isfile(CFG["skcom_dll"]):
        return False, "找不到 SKCOM.dll：%s" % CFG["skcom_dll"]
    r = bridge().skcom.login(user, pwd, timeout=240)
    return bool(r.get("ok")), r.get("msg", "")


def login_owl(user, pwd):
    """面板的雪鴞 Email／密碼 → 線上登入雪鴞（第一次要下載快取，約 3～5 分鐘）。"""
    r = bridge().owl.login(user, pwd, timeout=900, type="account")
    return bool(r.get("ok")), r.get("msg", "")


def _cfd_busy():
    """同一個 CFD 帳號只能一條 API 連線：交易台／報價服務／K 線同步開著就不要登入（會互踢）。"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process -Filter \"name like 'python%'\" | "
                            "ForEach-Object { $_.CommandLine }"],
                           capture_output=True, timeout=20, creationflags=0x08000000)
        out = (r.stdout or b"").decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""
    for n in ("cfd_desk.py", "quote_server.py", "cfd_kline_sync.py", "smoke_test.py", "kline_export.py"):
        if n in out:
            return n
    return ""


def login_cfd(user, pwd):
    """面板的群益CFD 帳號／密碼 → 真的登入 TE API（只查歷史 K 線，不下單）。"""
    if in_order_window():
        return False, "下單時段（平日 22:30～23:30）不開新的群益連線，請 23:30 後再連"
    cfg = Path(CFG["cfd_bot"]) / "client.config.toml"
    if not cfg.is_file():
        return False, "找不到群益CFD 設定檔：%s" % cfg
    busy = _cfd_busy()
    if busy:
        return False, "群益CFD 的 %s 正在執行，同一帳號只能一條 API 連線，請先關掉它再連" % busy
    w = bridge().cfd
    w.stop()                                   # 同一程序 logout 後 3 分鐘內不能再登入，每次都開新的
    r = w.login(user, pwd, timeout=180)
    return bool(r.get("ok")), r.get("msg", "")


def logout(which):
    b = bridge()
    {"skcom": b.skcom, "owl": b.owl, "cfd": b.cfd}[which].stop()


# ---------------------------------------------------------------- 對外介面
def underlying_stock(code):
    """股票期貨代碼（KUF12 台玻12、QFF12 小台積電12）→ 標的現股代號；不是股票期貨回 ""。
    商品檔沒有標的欄位，用名稱推：去掉結尾月份／「近」與開頭「小」，再對雪鴞股票名稱。"""
    import re
    n = names()
    nm = n.get(str(code or "").strip().upper(), "")
    m = re.fullmatch(r"(小?)(.+?)(近|\d{2})", nm)
    if not m:
        return ""
    base = m.group(2)
    for k, v in n.items():
        if v.strip() == base and re.fullmatch(r"\d{4,6}[A-Z]?", k):
            return k
    return ""


def bars(symbol, count=260, interval="day", fallback=True):
    """回傳 K 線 list（格式同 mock_data.generate_mock_bars）；拿不到回 []。
    順序：面板登入的群益／雪鴞（透過中繼）→ 本機雪鴞匯出檔／群益同步檔／行情中樞；
    股票期貨沒有自己的 K 線時（fallback）改畫標的現股。"""
    kind, sym = classify(symbol)
    if fallback and kind == "fut":
        import re
        got = bars(symbol, count, interval, fallback=False)
        if interval != "day" or len(got) >= 60:
            if got:
                return got
        # 新月份合約歷史很短（例如 KUF12 只有 10 根日 K）→ 改用近月連續（KUF00）才有足夠的技術分析資料
        if re.fullmatch(r"[A-Z]{2,3}F\d{2}", sym):
            cont = bars(sym[:-2] + "00", count, interval, fallback=False)
            if len(cont) > len(got):
                return cont
        if got:
            return got
        u = underlying_stock(sym)       # 最後才用標的現股
        return bars(u, count, interval, fallback=False) if u else []
    got = _from_bridge(kind, sym, interval, count)
    if got:
        return got
    try:
        if interval == "day":
            if kind == "fut":
                return _fut_daily(sym, count)
            return _owl_daily("tw" if kind == "tw" else "us", sym, count)
        if kind == "fut":
            return _fut_minutes(sym)[-max(count, 1) * 4:]
        if kind == "tw":
            return _hub_minutes(sym, 5)
    except Exception as exc:  # noqa: BLE001
        if kind == "us" and _cache.get("us_off"):
            return []
        msg = "%s %s：%s" % (kind, interval, exc)
        if msg not in _cache.setdefault("warned", set()):
            _cache["warned"].add(msg)
            print("[真實資料] %s 讀取失敗：%s" % (symbol, exc), file=sys.stderr)
    return []


def quote(symbol):
    """最近一個交易日：收盤、漲跌%、高低、量、日期。"""
    b = bars(symbol, count=2, interval="day", fallback=False)
    if not b:
        return None
    last = b[-1]
    prev = b[-2]["close"] if len(b) > 1 else last["open"]
    pct = (last["close"] / prev - 1) * 100 if prev else 0.0
    return dict(close=last["close"], pct=round(pct, 2), high=last["high"], low=last["low"],
                volume=last["volume"], date=last["time"])


def name_of(symbol, default=""):
    kind, sym = classify(symbol)
    return names().get(sym, default)


# ---------------------------------------------------------------- 群益帳務（Q1 在倉）
def _bridge_get(path, timeout=120):
    b = os.environ.get("ALUMI_BRIDGE", "")
    if not b or ":" not in b:
        return None
    import urllib.request
    port, token = b.split(":", 1)
    req = urllib.request.Request("http://127.0.0.1:%s%s" % (port, path), headers={"X-Alumi": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        print("[真實資料] 中繼查詢失敗：%s" % exc, file=sys.stderr)
        return None


def _num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return None


def _fut_quote_code(prod):
    p = prod.upper()
    for pre, code in (("MTX", "MTX00"), ("MXF", "MTX00"), ("TMF", "TM0000"), ("TXF", "TX00"), ("TX", "TX00")):
        if p.startswith(pre):
            return code
    return ""


def parse_positions(raw):
    """群益帳務原始字串 → Q1 列 (代號, 商品, 方向, 庫存, 均價, 現價, 目標, 停損)。目標／停損群益沒有，留空。
    期貨 OnOpenInterest：市場別,帳號,商品,買賣別,未平倉,當沖未平倉,平均成本,一點價值,手續費,交易稅,登入ID
    證券 OnRealBalanceReport：欄位依群益版本不同，這裡用「4～6 碼股票代號＋後面第一個正整數＝股數」判斷。"""
    import re
    rows = []
    for kind, line in raw or []:
        s = str(line).strip()
        if not s or s.startswith("##") or s.startswith("001") or "NO DATA" in s.upper():
            continue
        f = [x.strip() for x in s.split(",")]
        if kind == "TF" and len(f) >= 7:
            prod, side, qty, avg = f[2], f[3].upper(), _num(f[4]), _num(f[6])
            if not qty:
                continue
            qcode = _fut_quote_code(prod) or prod
            q = quote(qcode)
            rows.append((prod, names().get(prod) or name_of(qcode, prod), "LONG" if side.startswith("B") else "SHORT",
                         int(qty), round(avg, 2) if avg is not None else "", round(q["close"], 2) if q else "", "", ""))
        elif kind == "TS":
            code_i = next((i for i, x in enumerate(f) if re.fullmatch(r"\d{4,5}[A-Z]?|\d{6}", x) and len(x) <= 6), None)
            if code_i is None:
                continue
            # 實測格式：股票代號,市場別(T),…,第 7 欄＝現股庫存(股),…；沒有均價
            code = f[code_i]
            nm = name_of(code, code)
            nums = [(_num(x), x) for x in f[code_i + 1:]]
            qty = int(_num(f[code_i + 6]) or 0) if len(f) > code_i + 6 else 0
            if not qty:
                qty = next((int(v) for v, x in nums if v and v > 0 and "." not in x), 0)
            avg = next((v for v, x in nums if v and "." in x), None)
            if not qty:
                continue
            q = quote(code)
            rows.append((code, nm, "LONG", qty, round(avg, 2) if avg else "", round(q["close"], 2) if q else "", "", ""))
    return rows


def positions():
    """→ (rows, 說明文字)。沒登入群益 → ([], 提示)。"""
    d = _bridge_get("/positions")
    if d is None:
        return [], "未透過登入頁開啟，或資料中繼沒有啟動"
    p = d.get("positions")
    if p is None:
        return [], "群益尚未用帳密登入：請在登入頁「群益證券／期貨」填身分證字號與密碼後連線，再開戰情室"
    if not p.get("ok"):
        return [], p.get("msg", "帳務查詢失敗")
    rows = parse_positions(p.get("raw"))
    note = "群益帳務 %s　共 %d 筆" % (time.strftime("%H:%M"), len(rows))
    if p.get("note"):
        note += "（%s）" % p["note"]
    if not rows:
        note += "：目前沒有庫存／未平倉"
    return rows, note


# ---------------------------------------------------------------- Q4 台股熱力圖（雪鴞）
def tw_heat_rows(top=80):
    """雪鴞本機資料：市值前 N 大，依「產業名稱／指數彙編分類」分組。"""
    pd = _pd()
    base = MSMP.parent / "data" / "每日快照" / "台股產業對照表"
    files = sorted(base.glob("*.parquet"))
    if not files:
        return []
    ind = pd.read_parquet(files[-1])
    ind = ind.sort_values("資料日").drop_duplicates("股票代號", keep="last").set_index("股票代號")
    cap = _pd().read_parquet(MSMP / "tw" / "日_K" / "市值_百萬.parquet").iloc[-1]
    chg = _owl("tw", "Close").iloc[-1] / _owl("tw", "Close").iloc[-2] * 100 - 100
    vol = _owl("tw", "Volume").iloc[-1]
    close = _owl("tw", "Close").iloc[-1]
    codes = [c for c in cap.dropna().sort_values(ascending=False).index if c in ind.index][:top]
    out = []
    for c in codes:
        r = ind.loc[c]
        out.append(dict(sym=c, name=str(r["股票名稱"]), sector=str(r["產業名稱"] or "其他"),
                        industry=str(r["指數彙編分類"] or r["產業名稱"] or "其他"), price=round(float(close[c]), 2),
                        chg=round(float(chg[c]), 2), vol=round(float(vol[c] or 0) / 1000, 1),
                        cap=round(float(cap[c]) / 1000, 1), cap_unit="十億元"))
    return out


# ---------------------------------------------------------------- 策略股池：雪鴞全市場
def _tw_table(folder, field):
    key = ("tbl", folder, field)
    if key not in _cache:
        try:
            _cache[key] = _pd().read_parquet(MSMP / "tw" / folder / (field + ".parquet"))
        except Exception as exc:  # noqa: BLE001
            _cache[key] = exc
    v = _cache[key]
    return None if isinstance(v, Exception) else v


def _industry_map():
    if "ind" not in _cache:
        try:
            base = MSMP.parent / "data" / "每日快照" / "台股產業對照表"
            ind = _pd().read_parquet(sorted(base.glob("*.parquet"))[-1])
            _cache["ind"] = ind.sort_values("資料日").drop_duplicates("股票代號", keep="last").set_index("股票代號")
        except Exception:  # noqa: BLE001
            _cache["ind"] = None
    return _cache["ind"]


def universe_bars(count=60):
    """雪鴞本機日線：{代號: [bars]}，全部上市櫃（含 ETF），最近 count 根。"""
    key = ("univ", count)
    if key in _cache:
        return _cache[key]
    O, H, L, C, V = (_owl("tw", f).tail(count) for f in ("Open", "High", "Low", "Close", "Volume"))
    days = [str(i.date()) for i in C.index]
    out = {}
    for sym in C.columns:
        c = C[sym].values
        if c[-1] != c[-1]:          # 最後一天沒收盤（下市／停牌）
            continue
        o, h, l, v = O[sym].values, H[sym].values, L[sym].values, V[sym].values
        bars = [dict(time=days[i], open=float(o[i]), high=float(h[i]), low=float(l[i]), close=float(c[i]),
                     volume=float(v[i] if v[i] == v[i] else 0)) for i in range(len(days)) if c[i] == c[i]]
        if bars:
            out[str(sym)] = bars
    _cache[key] = out
    return out


def stock_info(sym):
    """股池列：名稱、漲跌%、量（張）、周轉率、成交額（億）、產業。"""
    nm = names().get(sym, sym)
    d = dict(name=nm, pct=0.0, volume=0, turnover=0.0, amt_yi=0.0, industry="", sub_industry="")
    try:
        C = _owl("tw", "Close")
        if sym in C.columns:
            c = C[sym].dropna()
            if len(c) >= 2:
                d["pct"] = round(float(c.iloc[-1] / c.iloc[-2] * 100 - 100), 2)
        V = _owl("tw", "Volume")
        if sym in V.columns:
            d["volume"] = int(V[sym].iloc[-1] or 0)
        amt = _tw_table("日_K", "成交額_百萬")
        if amt is not None and sym in amt.columns:
            d["amt_yi"] = round(float(amt[sym].iloc[-1] or 0) / 100, 2)
        ind = _industry_map()
        if ind is not None and sym in ind.index:
            r = ind.loc[sym]
            d["industry"] = str(r["產業名稱"] or "")
            d["sub_industry"] = str(r["指數彙編分類"] or "")
            sh = r["發行總股數"]
            if sh and sh == sh and d["volume"]:
                d["turnover"] = round(d["volume"] * 1000 / (float(sh) * 1000) * 100, 2)   # 發行總股數單位：千股
    except Exception:  # noqa: BLE001
        pass
    return d


# ---------------------------------------------------------------- 研究室：八區報告（只整理數字，不含買賣建議）
def _last(folder, field, sym, n=1):
    df = _tw_table(folder, field)
    if df is None or sym not in df.columns:
        return None
    s = df[sym].dropna()
    if s.empty:
        return None
    return s.tail(n) if n > 1 else (s.index[-1], s.iloc[-1])


def _fmt(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if abs(f) >= 1e4:
        return "{:,.0f}".format(f)
    return ("{:,.%df}" % nd).format(f)


def _d(i):
    return str(getattr(i, "date", lambda: i)())


def research(sym):
    """→ {section_key: 文字}。全部來自雪鴞本機資料（每晚 22:00／23:40 更新），只列數字不做建議。"""
    sym = resolve_symbol(sym)
    out = {}
    nm = names().get(sym, sym)
    bars = _owl_daily("tw", sym, 260) if sym else []
    if not bars:
        msg = "雪鴞資料裡找不到 %s（研究室目前只支援台股上市櫃／ETF）。" % sym
        return {k: msg for k in ("summary", "inst", "finance", "chip", "hot", "industry", "research", "tech")}
    c = [b["close"] for b in bars]
    last = bars[-1]
    ma = lambda n: sum(c[-n:]) / n if len(c) >= n else None  # noqa: E731
    hi52, lo52 = max(b["high"] for b in bars), min(b["low"] for b in bars)
    info = stock_info(sym)
    pe = _last("日_指標", "本益比", sym)
    pb = _last("日_指標", "股價淨值比", sym)
    cap = _last("日_K", "市值_百萬", sym)
    L = ["%s %s　資料日 %s" % (sym, nm, last["time"]),
         "收盤 %s（%+.2f%%）　成交 %s 張　成交額 %s 億" % (_fmt(last["close"]), info["pct"], _fmt(info["volume"], 0), _fmt(info["amt_yi"])),
         "52 週高 %s／低 %s　距高點 %+.1f%%" % (_fmt(hi52), _fmt(lo52), (last["close"] / hi52 - 1) * 100),
         "市值 %s 億　本益比 %s　股價淨值比 %s" % (_fmt(cap[1] / 100 if cap else None, 0), _fmt(pe[1] if pe else None),
                                       _fmt(pb[1] if pb else None)),
         "產業：%s／%s" % (info["industry"] or "—", info["sub_industry"] or "—")]
    out["summary"] = "\n".join(L)

    L = []
    for lab, fld in (("外資", "外資買賣超張數"), ("投信", "投信買賣超張數"), ("自營商", "自營商買賣超張數"),
                     ("三大法人合計", "三大法人買賣超_張數"), ("主力", "主力買賣超張數"), ("八大行庫", "八大行庫_買賣超張數")):
        s = _last("日_三大法人", fld, sym, 20)
        if s is None or isinstance(s, tuple):
            continue
        L.append("%-6s 今日 %s 張　近 5 日 %s　近 20 日 %s" % (lab, _fmt(s.iloc[-1], 0), _fmt(s.tail(5).sum(), 0), _fmt(s.sum(), 0)))
    for lab, fld in (("外資持股成本", "外資持股成本"), ("三大法人持股成本", "三大法人持股成本"), ("主力月均成本", "主力成本_月均")):
        v = _last("日_三大法人", fld, sym)
        if v:
            L.append("%s %s" % (lab, _fmt(v[1])))
    out["inst"] = "\n".join(L) or "沒有法人資料"

    L = []
    for lab, folder, fld in (("累計 EPS", "季財報_財務指標", "公告累計EPS_元"), ("ROE", "季財報_財務指標", "ROE_稅後權益報酬率"),
                             ("ROA", "季財報_財務指標", "ROA_稅後資產報酬率"), ("每股淨值", "季財報_財務指標", "每股淨值"),
                             ("營業毛利率", "季財報_財務指標", "營業毛利率"), ("營業利益率", "季財報_財務指標", "營業利益率"),
                             ("流動比率", "季財報_財務指標", "流動比率")):
        v = _last(folder, fld, sym)
        if v:
            L.append("%-6s %s（%s）" % (lab, _fmt(v[1]), _d(v[0])))
    for lab, fld in (("月營收(千)", "金額_千"), ("營收 MoM%", "MoM"), ("營收 YoY%", "YoY"), ("累計 YoY%", "累積YoY")):
        v = _last("月_營收", fld, sym)
        if v:
            L.append("%-8s %s（%s）" % (lab, _fmt(v[1]), _d(v[0])))
    dy = _last("季股利資訊", "年殖利率", sym)
    if dy:
        L.append("年殖利率 %s%%（%s）" % (_fmt(dy[1]), _d(dy[0])))
    out["finance"] = "\n".join(L) or "沒有財報資料（ETF 沒有財報）"

    L = []
    for lab, fld in (("融資餘額(張)", "融資餘額_張"), ("融資增減(張)", "融資增減_張"), ("融資使用率%", "融資使用率"),
                     ("融券餘額(張)", "融券餘額_張"), ("券資比%", "券資比"), ("借券賣出餘額(張)", "借券賣出餘額_張")):
        v = _last("日_融資券", fld, sym)
        if v:
            L.append("%-10s %s" % (lab, _fmt(v[1], 2 if "%" in lab else 0)))
    for lab, fld in (("千張大戶比例%", "張數1000張以上_比例"),):
        s = _last("週_大小股東持股", fld, sym, 5)
        if s is not None and not isinstance(s, tuple) and len(s):
            L.append("%s %s（%s，4 週前 %s）" % (lab, _fmt(s.iloc[-1]), _d(s.index[-1]), _fmt(s.iloc[0])))
    for n in (5, 20, 60):
        v = _last("其他_籌碼集中", "主力買賣超張數_%d日" % n, sym)
        if v:
            L.append("主力 %d 日買賣超 %s 張" % (n, _fmt(v[1], 0)))
    out["chip"] = "\n".join(L) or "沒有籌碼資料"

    L = []
    dt = _last("日_K", "當沖量", sym)
    if dt and info["volume"]:
        L.append("當沖量 %s 張（佔成交 %.1f%%）" % (_fmt(dt[1], 0), float(dt[1]) / info["volume"] * 100))
    try:
        C = _owl("tw", "Close")
        pct = (C.iloc[-1] / C.iloc[-2] * 100 - 100).dropna()
        amt = _tw_table("日_K", "成交額_百萬")
        if sym in pct.index:
            L.append("今日漲跌 %+.2f%%，全市場排名第 %d／%d" % (pct[sym], int((pct > pct[sym]).sum()) + 1, len(pct)))
        if amt is not None and sym in amt.columns:
            a = amt.iloc[-1].dropna()
            L.append("成交額排名第 %d／%d" % (int((a > a[sym]).sum()) + 1, len(a)))
    except Exception:  # noqa: BLE001
        pass
    ind = _industry_map()
    if ind is not None and sym in ind.index:
        cp = str(ind.loc[sym]["概念股"] or "")
        grp = str(ind.loc[sym]["集團股"] or "")
        if grp and grp != "nan":
            L.append("集團：%s" % grp)
        if cp and cp != "nan":
            L.append("概念股：%s" % "、".join(cp.split(",")[:12]))
    out["hot"] = "\n".join(L) or "沒有資料"

    L = []
    if ind is not None and sym in ind.index:
        sub = ind.loc[sym]["指數彙編分類"]
        peers = [p for p in ind.index[ind["指數彙編分類"] == sub] if p != sym]
        try:
            C = _owl("tw", "Close")
            capdf = _tw_table("日_K", "市值_百萬")
            pct = C.iloc[-1] / C.iloc[-2] * 100 - 100
            peers = [p for p in peers if p in C.columns and C[p].iloc[-1] == C[p].iloc[-1]]
            if capdf is not None:
                peers.sort(key=lambda p: -float(capdf[p].iloc[-1] or 0) if p in capdf.columns else 0)
            grp_pct = pct[[sym] + peers].dropna()
            L.append("同類（%s）共 %d 檔，今日平均 %+.2f%%" % (sub, len(grp_pct), grp_pct.mean()))
            for p in peers[:8]:
                L.append("  %s %s　%s（%+.2f%%）" % (p, names().get(p, p), _fmt(C[p].iloc[-1]), pct[p]))
        except Exception:  # noqa: BLE001
            pass
    out["industry"] = "\n".join(L) or "沒有產業資料"

    L = []
    for lab, fld in (("Beta 一年", "Beta一年"), ("Beta 三月", "Beta三月")):
        v = _last("日_CAPM", fld, sym)
        if v:
            L.append("%s %s" % (lab, _fmt(v[1])))
    peg = _last("日_指標", "peg", sym)
    if peg:
        L.append("PEG %s" % _fmt(peg[1]))
    L.append("")
    L.append("研究報告文字要接 AI 才能寫；這區目前只列可量化的數字。")
    out["research"] = "\n".join(L)

    L = ["MA5 %s　MA20 %s　MA60 %s　MA240 %s" % tuple(_fmt(ma(n)) for n in (5, 20, 60, 240))]
    pos = [n for n in (5, 20, 60, 240) if ma(n) and last["close"] > ma(n)]
    L.append("收盤站上：%s" % ("、".join("MA%d" % n for n in pos) or "都沒有"))
    for lab, fld in (("K", "K"), ("D", "D"), ("RSI6", "rsi_6"), ("MACD 柱", "macd_hist"), ("ADX", "ADX"),
                     ("布林上軌", "bulin_upper"), ("布林下軌", "bulin_lower")):
        v = _last("日_技術指標", fld, sym)
        if v:
            L.append("%-8s %s" % (lab, _fmt(v[1])))
    out["tech"] = "\n".join(L)
    foot = "\n\n資料來源：雪鴞（本機每日匯出）。僅整理歷史數字，不構成投資建議。"
    return {k: v + foot for k, v in out.items()}
