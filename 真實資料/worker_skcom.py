# -*- coding: utf-8 -*-
"""
群益 SKCOM 工作程式（唯讀行情，不下單）。由登入連接頁的資料中繼（bridge.py）啟動。

為什麼是獨立程式：SKCOM 是 COM 元件，要系統 Python（有 comtypes／pywin32）跑，而且要自己的訊息迴圈。
溝通方式：stdin 一行一個 JSON 指令，stdout 一行一個 JSON 回覆（帶同一個 id）。
帳密只從 stdin 傳進來、只放在記憶體，登入完就刪掉；不寫檔、不寫 log、不印出。

指令：
  {"id":1,"cmd":"login","user":"身分證字號","pwd":"密碼"}       → {"id":1,"ok":true,"msg":"..."}
  {"id":2,"cmd":"kline","code":"2330","kind":"day"|"min","minutes":5,"days":260}
  {"id":3,"cmd":"positions"}   → 帳務（期貨未平倉 GetOpenInterest、證券庫存 GetRealBalanceReport），只查詢
  {"id":4,"cmd":"quit"}
"""
import datetime as dt
import json
import logging
import os
import queue
import sys
import threading
import time

SKBOT = os.environ.get("ALUMI_SKBOT", "")
DLL = os.environ.get("ALUMI_SKCOM_DLL", r"C:/SKCOM/x64/SKCOM.dll")
sys.path.insert(0, SKBOT)
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(level=logging.INFO, filename=os.path.join(LOG_DIR, "worker_skcom.log"), encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker_skcom")

_out_lock = threading.Lock()


def reply(obj):
    with _out_lock:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def reader(q):
    for line in sys.stdin:
        line = line.strip()
        if line:
            try:
                q.put(json.loads(line))
            except ValueError:
                pass
    q.put({"cmd": "quit"})


def main():
    from kline_export import KTYPE_DOMESTIC, parse_kline_line
    from skcom_base import SkcomError, SkcomSession
    from skcom_products import is_end_marker

    q = queue.Queue()
    threading.Thread(target=reader, args=(q,), daemon=True).start()
    s = SkcomSession(DLL, log_dir=os.path.join(SKBOT, "CapitalLog_alumi"), authority=0,
                     need_order=True, need_quote=True)     # 下單元件只用來「查帳務」，這支程式沒有任何送單指令
    st = {"rows": [], "done": False, "last": 0.0, "on": False}

    def on_kline(_no, data):
        if not st["on"]:
            return
        st["last"] = time.time()
        if is_end_marker(data) or str(data).strip() == "":
            st["done"] = True
            return
        r = parse_kline_line(data)
        if r is not None:
            st["rows"].append(r)

    s.on("quote.OnNotifyKLineData", on_kline)
    acct = {"init": False, "list": [], "note": "", "raw": [], "last": 0.0}

    def on_acct_data(kind):
        def f(*args):
            acct["last"] = time.time()
            acct["raw"].append((kind, str(args[-1]) if args else ""))
        return f

    s.on("order.OnOpenInterest", on_acct_data("TF"))
    s.on("order.OnRealBalanceReport", on_acct_data("TS"))
    logged = False
    last_ka = time.time()
    try:
        s.open()
        while True:
            try:
                req = q.get(timeout=0.05)
            except queue.Empty:
                s.pump(0.05)
                if logged and time.time() - last_ka > 15:
                    s._keepalive()
                    last_ka = time.time()
                continue
            rid, cmd = req.get("id"), req.get("cmd")
            if cmd == "quit":
                break
            if cmd == "login":
                user, pwd = req.pop("user", ""), req.pop("pwd", "")
                req.clear()
                try:
                    s.login(user, pwd)
                    del user, pwd
                    s.enter_quote_monitor()
                    if not s.wait_quote_ready(120):
                        reply({"id": rid, "ok": False, "msg": "已登入，但國內行情連線逾時（沒收到 3003）"})
                        continue
                    s.pump(1.0)
                    logged = True
                    log.info("登入成功、國內行情已連線")
                    reply({"id": rid, "ok": True, "msg": "群益登入成功，國內行情已連線"})
                except SkcomError as e:
                    log.warning("登入失敗：%s", e)
                    reply({"id": rid, "ok": False, "msg": "群益登入失敗：%s" % e})
                except Exception as e:  # noqa: BLE001
                    log.exception("登入例外")
                    reply({"id": rid, "ok": False, "msg": "群益登入失敗：%s" % e})
                continue
            if cmd == "kline":
                if not logged:
                    reply({"id": rid, "ok": False, "msg": "尚未登入"})
                    continue
                code = str(req.get("code", "")).upper()
                kind = "min" if req.get("kind") == "min" else "day"
                minutes = int(req.get("minutes") or 5)
                days = int(req.get("days") or (400 if kind == "day" else 6))
                end = dt.date.today()
                start = end - dt.timedelta(days=int(days * 1.5) + 10 if kind == "day" else days + 4)
                am = 1 if code.endswith("00") else 0          # 期貨只取日盤
                st.update(rows=[], done=False, on=True)
                try:
                    s.ensure_quote()
                    rc = s.try_call("KLine %s" % code, s.quote.SKQuoteLib_RequestKLineAMByDate, code,
                                    KTYPE_DOMESTIC[kind], 1, am, start.strftime("%Y%m%d"), end.strftime("%Y%m%d"),
                                    minutes if kind == "min" else 1)
                    if rc not in (0, 3021):
                        raise RuntimeError("群益回傳代碼 %s（%s）" % (rc, s.message(rc)))
                    st["last"] = time.time()
                    s.wait_for(lambda: st["done"] or time.time() - st["last"] > 3.0, 90, "K 線 %s" % code)
                    bars = []
                    for r in st["rows"]:
                        if kind == "day":
                            t = "%s-%s-%s" % (r["date"][:4], r["date"][4:6], r["date"][6:])
                        else:
                            if not r["time"]:
                                continue
                            t_end = dt.datetime.strptime(r["date"] + r["time"], "%Y%m%d%H%M")
                            t = (t_end - dt.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")
                        bars.append([t, r["open"], r["high"], r["low"], r["close"], r["volume"]])
                    log.info("K 線 %s %s → %d 根", code, kind, len(bars))
                    reply({"id": rid, "ok": True, "bars": bars})
                except Exception as e:  # noqa: BLE001
                    reply({"id": rid, "ok": False, "msg": str(e)})
                finally:
                    st["on"] = False
                continue
            if cmd == "positions":
                if not logged:
                    reply({"id": rid, "ok": False, "msg": "尚未登入"})
                    continue
                try:
                    if not acct["init"]:
                        s.init_order()
                        try:
                            s.read_cert()
                        except Exception as e:  # noqa: BLE001  查詢通常不需憑證，記下來就好
                            acct["note"] = "憑證驗章失敗（%s），仍嘗試查詢" % e
                        acct["list"] = s.get_accounts(wait=3.0)
                        acct["init"] = True
                    acct["raw"] = []
                    asked = []
                    for a in acct["list"]:
                        m, full = a["market"].upper(), a["full_account"]
                        if m.startswith("TF") or m.startswith("TO"):
                            fn, name = s.order.GetOpenInterest, "GetOpenInterest"
                        elif m.startswith("TS"):
                            fn, name = s.order.GetRealBalanceReport, "GetRealBalanceReport"
                        else:
                            continue
                        for _try in range(4):          # 1019＝上一筆查詢還在處理，等一下再查
                            rc = s.try_call(name, fn, s.user_id, full)
                            if rc != 1019:
                                break
                            s.pump(3.0)
                        asked.append(m)
                        acct["last"] = time.time()
                        s.wait_for(lambda: time.time() - acct["last"] > 2.5, 20, "帳務 %s" % m)
                    with open(os.path.join(LOG_DIR, "positions_raw.txt"), "w", encoding="utf-8") as fh:
                        fh.write("\n".join("%s\t%s" % r for r in acct["raw"]))   # 只存在本機，供核對格式
                    log.info("帳務查詢：%s → %d 筆原始資料", ",".join(asked), len(acct["raw"]))
                    reply({"id": rid, "ok": True, "raw": acct["raw"], "note": acct["note"],
                           "markets": [a["market"] for a in acct["list"]]})
                except Exception as e:  # noqa: BLE001
                    log.exception("帳務查詢失敗")
                    reply({"id": rid, "ok": False, "msg": "帳務查詢失敗：%s" % e})
                continue
            reply({"id": rid, "ok": False, "msg": "不認得的指令"})
    finally:
        try:
            s.close()
        except Exception:  # noqa: BLE001
            pass
        log.info("結束")


if __name__ == "__main__":
    main()
