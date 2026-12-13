# -*- coding: utf-8 -*-
"""
雪鴞線上登入工作程式。由登入連接頁的資料中繼（bridge.py）用「裝雪鴞的 python」啟動。
stdin 一行一個 JSON 指令，stdout 一行一個 JSON 回覆。帳密只從 stdin 傳進來、只在記憶體，登入完就刪。

  {"id":1,"cmd":"login","user":"Email","pwd":"密碼","type":"account"}
  {"id":2,"cmd":"bars","code":"2330","market":"tw"|"us","count":260}
  {"id":3,"cmd":"quit"}
"""
import contextlib
import io
import json
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass
OUT = sys.stdout


def reply(obj):
    OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
    OUT.flush()


def main():
    api = None
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        rid, cmd = req.get("id"), req.get("cmd")
        if cmd == "quit":
            break
        try:
            if cmd == "login":
                import snowyowl as so
                user, pwd = req.pop("user", ""), req.pop("pwd", "")
                typ = req.get("type") or "account"
                req.clear()
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                    api = so.login(user, pwd, type=typ)
                del user, pwd
                if not hasattr(api, "MSMP"):
                    api = None
                    reply({"id": rid, "ok": False, "msg": "雪鴞登入失敗（帳號或密碼不對，或伺服器連不上）"})
                    continue
                c = api.MSMP.日_K.Close
                token = "" if hasattr(api, "Data") else "（Token 無效：只有 MSMP／USMSMP）"
                reply({"id": rid, "ok": True,
                       "msg": "雪鴞登入成功：台股 %d 檔，資料到 %s%s" % (c.shape[1], str(c.index.max())[:10], token)})
            elif cmd == "bars":
                if api is None:
                    reply({"id": rid, "ok": False, "msg": "尚未登入"})
                    continue
                m = api.MSMP if req.get("market") != "us" else api.USMSMP
                code, count = str(req.get("code")), int(req.get("count") or 260)
                k = m.日_K
                cols = {}
                for f in ("Open", "High", "Low", "Close", "Volume"):
                    df = getattr(k, f)
                    if code not in df.columns:
                        cols = None
                        break
                    cols[f] = df[code]
                if not cols:
                    reply({"id": rid, "ok": True, "bars": []})
                    continue
                import pandas as pd
                d = pd.DataFrame(cols).dropna(subset=["Open", "High", "Low", "Close"]).tail(count)
                bars = [[str(i)[:10], float(r.Open), float(r.High), float(r.Low), float(r.Close),
                         float(0 if pd.isna(r.Volume) else r.Volume)] for i, r in d.iterrows()]
                reply({"id": rid, "ok": True, "bars": bars})
            else:
                reply({"id": rid, "ok": False, "msg": "不認得的指令"})
        except Exception as e:  # noqa: BLE001
            reply({"id": rid, "ok": False, "msg": "%s: %s" % (type(e).__name__, e)})


if __name__ == "__main__":
    main()
