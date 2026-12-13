# -*- coding: utf-8 -*-
"""
行動訊號的「發送小幫手」：由 push.py 用系統 Python 執行（系統 Python 有 keyring，面板 .venv 沒有）。

指令從 stdin 讀一行 JSON，結果以一行 JSON 印到 stdout；**任何輸出都不含 Token／Webhook 網址**。
  {"op":"set_secret","key":"tg:<id>","value":"..."}   寫入認證管理員（value 空字串＝刪除）
  {"op":"has_secret","keys":["tg:<id>","dc:<id>"]}   → {"ok":true,"has":{"tg:<id>":true,...}}
  {"op":"tg_chats","id":"<id>"}                      → 這個 Bot 最近收到訊息的聊天室（群組名＋ID）
  {"op":"probe","targets":[...]}                     → 每個目標能不能連
  {"op":"send","targets":[...],"text":"..."}         → 每個目標送出結果

機密存放：Windows 認證管理員，服務名 alumi-push；帳號 tg:<目標id>（Bot Token）、dc:<目標id>（Discord Webhook 網址）。
Telegram 目標沒填 Token／Chat ID 時，沿用 skcom_bot 的 Father Bot（服務名 skcom-telegram）。
只送通知，沒有任何下單功能。
"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

import keyring

SERVICE = "alumi-push"
FATHER = "skcom-telegram"
UA = "AlumiRiskPush/1.0"


def _secret(key):
    try:
        return keyring.get_password(SERVICE, key) or ""
    except Exception:  # noqa: BLE001
        return ""


def _set_secret(key, value):
    if value:
        keyring.set_password(SERVICE, key, value)
    else:
        try:
            keyring.delete_password(SERVICE, key)
        except Exception:  # noqa: BLE001
            pass


def _http(url, data=None, json_body=None, timeout=15):
    headers = {"User-Agent": UA}
    body = None
    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _err(exc):
    """錯誤訊息只留類型與狀態，不帶網址（網址裡有 Token）。"""
    if isinstance(exc, urllib.error.URLError):
        return "網路連不上（%s）" % type(getattr(exc, "reason", exc)).__name__
    return type(exc).__name__


def _tg_creds(t):
    tid = t.get("id", "")
    tok = _secret("tg:%s" % tid)
    cid = str(t.get("chat_id") or "").strip()
    if not tok:
        try:
            tok = keyring.get_password(FATHER, "token") or ""
        except Exception:  # noqa: BLE001
            tok = ""
    if not cid:
        try:
            cid = keyring.get_password(FATHER, "chat_id") or ""
        except Exception:  # noqa: BLE001
            cid = ""
    return tok, cid


def _tg_api(tok, method, params=None):
    st, raw = _http("https://api.telegram.org/bot%s/%s" % (tok, method), data=params or {})
    try:
        j = json.loads(raw)
    except ValueError:
        j = {"ok": False, "description": "HTTP %s" % st}
    return j


def _probe_one(t):
    kind = t.get("kind")
    try:
        if kind == "telegram":
            tok, cid = _tg_creds(t)
            if not tok:
                return False, "沒有 Bot Token（也沒有 Father Bot 可沿用）"
            if not cid:
                return False, "沒有 Chat ID"
            me = _tg_api(tok, "getMe")
            if not me.get("ok"):
                return False, "Token 無效（%s）" % me.get("description", "")[:60]
            ch = _tg_api(tok, "getChat", {"chat_id": cid})
            if not ch.get("ok"):
                return False, "@%s 找不到這個 Chat ID（%s）" % (me["result"].get("username"), ch.get("description", "")[:60])
            r = ch["result"]
            title = r.get("title") or " ".join(x for x in (r.get("first_name"), r.get("last_name")) if x) or r.get("username") or cid
            return True, "@%s → %s" % (me["result"].get("username"), title)
        if kind == "discord":
            url = _secret("dc:%s" % t.get("id", ""))
            if not url:
                return False, "沒有 Webhook 網址"
            st, raw = _http(url)
            if st != 200:
                return False, "Webhook 無效（HTTP %s）" % st
            j = json.loads(raw)
            return True, "Webhook「%s」" % (j.get("name") or "")
        return False, "不認得的類型 %s" % kind
    except Exception as exc:  # noqa: BLE001
        return False, _err(exc)


def _send_one(t, text):
    kind = t.get("kind")
    try:
        if kind == "telegram":
            tok, cid = _tg_creds(t)
            if not (tok and cid):
                return False, "Token 或 Chat ID 沒設定"
            j = _tg_api(tok, "sendMessage", {"chat_id": cid, "text": text, "disable_web_page_preview": "true"})
            return bool(j.get("ok")), "已送出" if j.get("ok") else "失敗（%s）" % j.get("description", "")[:80]
        if kind == "discord":
            url = _secret("dc:%s" % t.get("id", ""))
            if not url:
                return False, "沒有 Webhook 網址"
            st, raw = _http(url + ("&" if "?" in url else "?") + "wait=true", json_body={"content": text[:1900]})
            return st in (200, 204), "已送出" if st in (200, 204) else "失敗（HTTP %s）" % st
        return False, "不認得的類型 %s" % kind
    except Exception as exc:  # noqa: BLE001
        return False, _err(exc)


def _tg_chats(tid):
    tok, _cid = _tg_creds({"id": tid, "chat_id": "x"})
    if not tok:
        return {"ok": False, "msg": "沒有 Bot Token"}
    me = _tg_api(tok, "getMe")
    if not me.get("ok"):
        return {"ok": False, "msg": "Token 無效（%s）" % me.get("description", "")[:60]}
    up = _tg_api(tok, "getUpdates", {"limit": 100})
    if not up.get("ok"):
        return {"ok": False, "msg": "讀不到最近訊息（%s）" % up.get("description", "")[:80]}
    seen = {}
    for u in up.get("result", []):
        for k in ("message", "edited_message", "channel_post", "my_chat_member", "chat_member"):
            m = u.get(k)
            if not m:
                continue
            c = m.get("chat") or {}
            if "id" not in c:
                continue
            title = c.get("title") or " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or c.get("username") or ""
            typ = {"private": "個人", "group": "群組", "supergroup": "群組", "channel": "頻道"}.get(c.get("type"), c.get("type", ""))
            seen[str(c["id"])] = {"id": str(c["id"]), "title": title, "type": typ}
    return {"ok": True, "bot": me["result"].get("username"), "chats": list(seen.values())}


def main():
    try:
        req = json.loads(sys.stdin.readline() or "{}")
    except ValueError:
        print(json.dumps({"ok": False, "msg": "指令格式錯誤"}, ensure_ascii=False))
        return
    op = req.get("op")
    if op == "set_secret":
        key = str(req.get("key", ""))
        if not (key.startswith("tg:") or key.startswith("dc:")):
            out = {"ok": False, "msg": "key 不合法"}
        else:
            _set_secret(key, str(req.get("value") or "").strip())
            out = {"ok": True}
    elif op == "has_secret":
        out = {"ok": True, "has": {k: bool(_secret(k)) for k in req.get("keys", [])},
               "father": bool(keyring.get_password(FATHER, "token"))}
    elif op == "tg_chats":
        out = _tg_chats(str(req.get("id", "")))
    elif op in ("probe", "send"):
        res = []
        for t in req.get("targets", []):
            ok, msg = _probe_one(t) if op == "probe" else _send_one(t, str(req.get("text", "")))
            res.append({"id": t.get("id"), "name": t.get("name"), "kind": t.get("kind"), "ok": ok, "msg": msg})
        out = {"ok": any(r["ok"] for r in res), "results": res}
    else:
        out = {"ok": False, "msg": "不認得的指令"}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
