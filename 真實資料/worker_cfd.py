# -*- coding: utf-8 -*-
"""
群益 CFD（TE API）工作程式 — 系統 Python 執行，工作目錄＝cfd_bot（有 client.config.toml 與 WebCA DLL）。
只做：登入、查歷史 K 線（get_history_bar）。沒有任何下單、改單、平倉指令。

stdin／stdout 一行一個 JSON：
  {"id":1,"cmd":"login","user":"...","pwd":"..."}   帳密只在記憶體，登入完就刪
  {"id":2,"cmd":"bars","code":"NVDA","res":"1D","days":400}
  {"id":3,"cmd":"quit"}                               一定先 logout（不 logout 直接結束會被鎖 12 小時）
"""
import json
import logging
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(filename=os.path.join(LOG_DIR, "worker_cfd.log"), level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker_cfd")

CFD_BOT = os.environ.get("ALUMI_CFDBOT") or os.getcwd()
os.chdir(CFD_BOT)                       # SDK 用 CWD 找 dll 與 logs；config 要相對路徑（絕對路徑含中文會 init 失敗）
sys.path.insert(0, CFD_BOT)

OUT = sys.stdout
sys.stdout = sys.stderr                 # SDK／print 的雜訊不要混進回覆管道
DAY_MS = 86_400_000
RESOLUTIONS = ("1m", "5m", "15m", "30m", "1H", "4H", "1D", "1W", "1M")   # 大小寫敏感
MAX_DAYS = {"1m": 30, "5m": 60, "15m": 120, "30m": 240, "1H": 400, "4H": 800, "1D": 3000, "1W": 5000, "1M": 9000}
DEADLINE = 60       # 一個 bars 指令最多 60 秒（中繼等 90 秒），時間到就回已抓到的部分，不會卡住


def reply(obj):
    OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
    OUT.flush()


def main():
    import cfte_messages as msg
    from cfte_cli import pick_account, tcp_precheck
    from cfte_client import ApiError, CfteSession

    st = {"s": None, "acc": None, "inst": {}}

    def symbol_of(code):
        c = code.upper().replace(".CFD", "")
        inst = st["inst"]
        for cand in (c, c + ".US", c.replace("/", "")):
            if cand in inst:
                return cand
        return None

    def page(ti, res, frm, to, wait):
        for attempt in range(2):
            try:
                env = st["s"].request(msg.get_history_bar(st["acc"], ti, res, frm, to, "ASC"), timeout=wait)
            except ApiError as exc:
                data = (exc.response or {}).get("data") or {}
                if exc.code == 0 and str(data.get("s", "")).lower() == "no_data":
                    return []
                if attempt == 0 and exc.code == 1 and "rate limit" in (exc.message or "").lower():
                    time.sleep(5)
                    continue
                raise
            return ((env.get("d") or {}).get("barDetails")) or []
        return []

    def logout():
        s = st["s"]
        if s is None:
            return
        try:
            if s.logged_in and s.is_connected:
                s.logout()
                log.info("已登出")
        except Exception as exc:  # noqa: BLE001
            log.warning("logout 失敗：%s", exc)
        try:
            s.close()
        except Exception:  # noqa: BLE001
            pass
        st["s"] = None

    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        rid, cmd = req.get("id"), req.get("cmd")
        try:
            if cmd == "quit":
                logout()
                reply({"id": rid, "ok": True})
                return
            if cmd == "login":
                user = str(req.pop("user", "")).strip().upper()
                pwd = str(req.pop("pwd", ""))
                if st["s"] is not None:
                    reply({"id": rid, "ok": False, "msg": "已經登入；要換帳號請先中斷再連（重登要重開程式）"})
                    continue
                tcp_precheck("./client.config.toml")
                s = CfteSession("./client.config.toml")
                s.__enter__()
                st["s"] = s
                s.connect(timeout=30)
                try:
                    # 不給 otp_provider：憑證需要申請／展期時直接停下，不會自動發簡訊
                    s.ensure_cert(user, pwd, renew_before_days=0, otp_provider=None)
                except Exception as exc:  # noqa: BLE001
                    del user, pwd
                    logout()
                    reply({"id": rid, "ok": False,
                           "msg": "群益CFD 憑證需要處理（%s）。請到 Downloads\\群益CFD API\\cfd_bot 執行一次 "
                                  "quickstart_login.py 完成簡訊驗證後再連" % str(exc)[:80]})
                    continue
                s.login(user, pwd)
                del user, pwd
                accounts = (s.request(msg.get_accounts()).get("d") or {}).get("accounts") or []
                live = [a for a in accounts if a.get("type") == "live" and a.get("status") == "ACTIVE"]
                acc = live[0] if live else pick_account(accounts, None)
                st["acc"] = int(acc["id"])
                items = (s.request(msg.get_instruments(st["acc"])).get("d") or {}).get("instruments") or []
                st["inst"] = {i["name"]: i for i in items}
                log.info("登入成功，帳戶類型 %s，商品 %d 檔", acc.get("type"), len(items))
                reply({"id": rid, "ok": True,
                       "msg": "群益CFD 登入成功（%s 帳戶，可查 %d 檔 CFD 的歷史 K 線）" % (acc.get("type"), len(items))})
                continue
            if cmd == "bars":
                if st["s"] is None:
                    reply({"id": rid, "ok": False, "msg": "尚未登入"})
                    continue
                name = symbol_of(req.get("code", ""))
                if not name:
                    reply({"id": rid, "ok": True, "bars": [], "msg": "群益CFD 沒有這個商品"})
                    continue
                ti = int(st["inst"][name]["tradableInstrumentId"])
                res = req.get("res", "1D")
                days = int(req.get("days", 400))
                if res not in RESOLUTIONS:
                    reply({"id": rid, "ok": False, "msg": "群益CFD 不支援週期 %s" % res})
                    continue
                days = max(1, min(days, MAX_DAYS[res]))
                log.info("查詢 %s %s %d 天…", name, res, days)
                t0 = time.time()
                now = int(t0 * 1000)
                frm, out = now - days * DAY_MS, []
                # 固定區間分頁：cur 每頁一定前進 step，不依賴回傳最後一根的時間
                # （舊寫法 cur＝最後一根 t+1，收盤後伺服器重複回同一根時每圈只前進 1 毫秒＝卡死）
                step = (90 if res in ("1D", "1W", "1M", "4H", "1H") else 30) * DAY_MS
                cur, partial = frm, False
                while cur < now:
                    left = DEADLINE - (time.time() - t0)
                    if left < 3:
                        partial = True
                        log.warning("%s %s 超過 %d 秒總時限，先回已抓到的部分", name, res, DEADLINE)
                        break
                    end = min(cur + step, now)
                    try:
                        got = page(ti, res, cur, end, min(30, left))
                    except TimeoutError:
                        partial = True
                        log.warning("%s %s 這一頁 %d 秒沒回應，先回已抓到的部分", name, res, int(min(30, left)))
                        break
                    log.info("  頁 %s～%s：%d 根（%.1f 秒）", datetime.fromtimestamp(cur / 1000).strftime("%m-%d %H:%M"),
                             datetime.fromtimestamp(end / 1000).strftime("%m-%d %H:%M"), len(got), time.time() - t0)
                    out += got
                    cur = end + 1
                    if cur < now:
                        time.sleep(1.05)          # QUOTES_HISTORY 60 次/分
                best = {}
                for b in out:
                    best[int(b["t"])] = b
                rows = []
                for t in sorted(best):
                    b = best[t]
                    d = datetime.fromtimestamp(t / 1000)
                    v = float(b.get("v") or 0)
                    rows.append([d.strftime("%Y-%m-%d") if res in ("1D", "1W", "1M") else d.strftime("%Y-%m-%d %H:%M"),
                                 float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), v if v > 0 else 0.0])
                log.info("K 線 %s %s %d 天 → %d 根（%.1f 秒%s）", name, res, days, len(rows),
                         time.time() - t0, "，未完整" if partial else "")
                reply({"id": rid, "ok": True, "bars": rows, "name": name, "partial": partial})
                continue
            reply({"id": rid, "ok": False, "msg": "不認得的指令"})
        except (Exception, SystemExit) as exc:  # noqa: BLE001  tcp_precheck／pick_account 會丟 SystemExit
            log.exception("指令 %s 失敗", cmd)
            if cmd == "login":
                logout()
            reply({"id": rid, "ok": False, "msg": "群益CFD：%s" % str(exc)[:200]})
    logout()                                    # stdin 關閉（登入頁被關）也要登出


if __name__ == "__main__":
    main()
