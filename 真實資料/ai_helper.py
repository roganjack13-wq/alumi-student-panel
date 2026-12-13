# -*- coding: utf-8 -*-
"""
研究室 AI 來源的「金鑰小幫手」：由 ai_providers.py 用系統 Python 執行（系統 Python 有 keyring，面板 .venv 沒有）。

指令從 stdin 讀一行 JSON，結果以一行 JSON 印到 stdout；**任何輸出都不含 API Key**。
  {"op":"set_secret","key":"openai","value":"..."}          寫入認證管理員（value 空字串＝刪除）
  {"op":"has_secret","keys":["openai","gemini"]}             → {"ok":true,"has":{"openai":true,...}}
  {"op":"ask","provider":"openai"|"gemini","model":"...","prompt":"..."}  → {"ok":true,"text":"..."}

機密存放：Windows 認證管理員，服務名 alumi-ai；帳號 openai（ChatGPT／OpenAI API Key）、gemini（Google Gemini API Key）。
"""
import json
import sys
import urllib.error
import urllib.request

import keyring

SERVICE = "alumi-ai"
UA = "AlumiResearch/1.0"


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


def _post(url, body, headers, timeout):
    h = {"User-Agent": UA, "Content-Type": "application/json"}
    h.update(headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(raw).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            msg = ""
        return e.code, {"_err": (msg or raw)[:200]}


def _ask_openai(model, prompt, timeout):
    key = _secret("openai")
    if not key:
        return {"ok": False, "msg": "還沒設定 ChatGPT（OpenAI）API Key"}
    st, d = _post("https://api.openai.com/v1/chat/completions",
                  {"model": model, "messages": [{"role": "user", "content": prompt}]},
                  {"Authorization": "Bearer " + key}, timeout)
    if st != 200:
        return {"ok": False, "msg": "OpenAI 回應 %s：%s" % (st, d.get("_err", ""))}
    try:
        return {"ok": True, "text": d["choices"][0]["message"]["content"]}
    except Exception:  # noqa: BLE001
        return {"ok": False, "msg": "OpenAI 回覆格式看不懂"}


def _ask_gemini(model, prompt, timeout):
    key = _secret("gemini")
    if not key:
        return {"ok": False, "msg": "還沒設定 Gemini API Key"}
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model
    st, d = _post(url, {"contents": [{"parts": [{"text": prompt}]}]}, {"x-goog-api-key": key}, timeout)
    if st != 200:
        return {"ok": False, "msg": "Gemini 回應 %s：%s" % (st, d.get("_err", ""))}
    try:
        parts = d["candidates"][0]["content"]["parts"]
        return {"ok": True, "text": "".join(p.get("text", "") for p in parts)}
    except Exception:  # noqa: BLE001
        return {"ok": False, "msg": "Gemini 回覆格式看不懂"}


def main():
    try:
        req = json.loads(sys.stdin.readline() or "{}")
    except Exception:  # noqa: BLE001
        print(json.dumps({"ok": False, "msg": "指令格式錯誤"}))
        return
    op = req.get("op")
    try:
        if op == "set_secret":
            _set_secret(str(req.get("key")), str(req.get("value") or "").strip())
            out = {"ok": True}
        elif op == "has_secret":
            out = {"ok": True, "has": {k: bool(_secret(k)) for k in req.get("keys", [])}}
        elif op == "ask":
            prov, model = req.get("provider"), req.get("model") or ""
            timeout = int(req.get("timeout") or 180)
            if prov == "openai":
                out = _ask_openai(model or "gpt-5-mini", req.get("prompt", ""), timeout)
            elif prov == "gemini":
                out = _ask_gemini(model or "gemini-flash-latest", req.get("prompt", ""), timeout)
            else:
                out = {"ok": False, "msg": "不支援的 AI 來源：%s" % prov}
        else:
            out = {"ok": False, "msg": "不支援的指令"}
    except Exception as exc:  # noqa: BLE001
        out = {"ok": False, "msg": type(exc).__name__}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
