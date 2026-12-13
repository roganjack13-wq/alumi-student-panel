# -*- coding: utf-8 -*-
"""
風控警示「行動訊號」的推播模組（open_risk_window.py 用 `import push` 載入）。

推播目標（Telegram 個人／群組可多組、Discord Webhook 可多組）在「推播設定」視窗（push_settings.py）設定：
名稱、Chat ID、開關存 push_targets.json；Bot Token、Webhook 網址存 Windows 認證管理員（服務名 alumi-push），
由使用者自己在視窗輸入，這裡不保存也不印出。Telegram 沒填 Token／Chat ID 就沿用 skcom_bot 的 Father Bot
（服務名 skcom-telegram）。面板的 .venv 沒有 keyring，所以用系統 Python 執行 push_helper.py。

開關與最後一次連線結果寫在同資料夾的 push_state.ini（只有 armed／last_ok／時間，沒有 Token）。
只送「通知」，沒有任何下單功能。
"""
import configparser
import json
import os
import subprocess
import sys
import threading
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "push_state.ini")
TARGETS = os.path.join(HERE, "push_targets.json")
HELPER = os.path.join(HERE, "push_helper.py")
REAL_DIR = os.path.join(os.path.dirname(HERE), "真實資料")
NOWIN = 0x08000000
_lock = threading.Lock()
DEFAULT_TARGETS = [{"id": "father", "kind": "telegram", "name": "Father Bot（預設）", "chat_id": "", "enabled": True}]
KIND_NAME = {"telegram": "Telegram", "discord": "Discord"}
_last_results = []


def _cfg():
    """沿用 真實資料\\real_data.py 的設定（系統 Python 位置）。"""
    try:
        if REAL_DIR not in sys.path:
            sys.path.insert(0, REAL_DIR)
        import real_data
        return real_data.CFG
    except Exception:  # noqa: BLE001
        return {"skcom_python": os.path.join(sys.base_prefix, "python.exe")}


def _read():
    cp = configparser.ConfigParser()
    try:
        cp.read(STATE, encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if not cp.has_section("push"):
        cp.add_section("push")
    return cp


def _write(**kw):
    with _lock:
        cp = _read()
        for k, v in kw.items():
            cp.set("push", k, str(v))
        cp.set("push", "updated", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        with open(STATE, "w", encoding="utf-8") as f:
            cp.write(f)


def _get(key, default="0"):
    return _read().get("push", key, fallback=default)


# ---------------------------------------------------------------- 推播目標
def load_targets():
    """→ [{id, kind(telegram/discord), name, chat_id, enabled}]；沒有設定檔就用 Father Bot。不含任何 Token。"""
    try:
        with open(TARGETS, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except Exception:  # noqa: BLE001
        pass
    return [dict(t) for t in DEFAULT_TARGETS]


def save_targets(targets):
    clean = [{k: t.get(k) for k in ("id", "kind", "name", "chat_id", "enabled")} for t in targets]
    with open(TARGETS, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)


def enabled_targets():
    return [t for t in load_targets() if t.get("enabled")]


def helper(op, timeout=40, **kw):
    """用系統 Python 跑 push_helper.py；機密走 stdin，回傳 dict（不含機密）。"""
    py = _cfg().get("skcom_python")
    if not py or not os.path.isfile(py):
        return {"ok": False, "msg": "找不到系統 Python：%s" % py}
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    for k in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    payload = json.dumps(dict(kw, op=op), ensure_ascii=False) + "\n"
    try:
        r = subprocess.run([py, "-X", "utf8", HELPER], input=payload, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, creationflags=NOWIN)
    except subprocess.TimeoutExpired:
        return {"ok": False, "msg": "推播連線逾時"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "msg": str(exc)}
    lines = (r.stdout or "").strip().splitlines()
    try:
        return json.loads(lines[-1])
    except Exception:  # noqa: BLE001
        err = (r.stderr or "").strip().splitlines()
        return {"ok": False, "msg": "小幫手沒有回應（%s）" % (err[-1][:120] if err else "無訊息")}


def summary(res):
    rows = res.get("results") or []
    if not rows:
        return res.get("msg") or "沒有啟用的推播目標（請按「推播設定」新增）"
    return "\n".join("%s %s｜%s：%s" % ("✅" if r["ok"] else "❌", KIND_NAME.get(r["kind"], r["kind"]), r["name"], r["msg"])
                     for r in rows)


def last_results_text():
    return summary({"results": _last_results}) if _last_results else ""


def probe_connection():
    """每個啟用中的目標測連線；至少一個成功就算連線。回 (ok, 訊息)，並記錄 last_ok。"""
    global _last_results
    tg = enabled_targets()
    if not tg:
        _write(last_ok=0)
        return False, "沒有啟用的推播目標（請按「推播設定」新增）"
    res = helper("probe", targets=tg)
    _last_results = res.get("results") or []
    ok = bool(res.get("ok"))
    _write(last_ok=1 if ok else 0)
    return ok, summary(res)


def is_push_armed():
    return _get("armed") == "1"


def connection_status():
    """(armed, last_ok, 標籤)；只讀狀態檔，不連網路（畫面刷新用）。"""
    armed, ok = is_push_armed(), _get("last_ok") == "1"
    if armed and ok:
        label = "已連線"
    elif armed:
        label = "連線異常"
    else:
        label = "未開啟"
    return armed, ok, label


def set_push_enabled(on):
    """開：先測連線，成功才開；關：直接關。回 (成功與否, 訊息)。"""
    if not on:
        _write(armed=0)
        return True, "行動訊號已關閉"
    ok, msg = probe_connection()
    _write(armed=1 if ok else 0)
    return ok, msg


def display_name(code):
    try:
        if REAL_DIR not in sys.path:
            sys.path.insert(0, REAL_DIR)
        import real_data
        name = real_data.name_of(code, "")
        return "%s %s" % (code, name) if name and name != code else str(code)
    except Exception:  # noqa: BLE001
        return str(code)


def _text(alert_type, symbol, value, threshold, extra, stock_name):
    lines = ["⚠️ 風控警示｜%s" % alert_type,
             "商品：%s" % (stock_name or symbol),
             "現價：%s" % value,
             "條件：%s" % threshold]
    if extra:
        lines.append(extra)
    lines.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return "\n".join(lines)


def send_text(text):
    """把一段文字送到所有啟用中的目標；回 (至少一個成功, 每個目標結果文字)。"""
    global _last_results
    res = helper("send", targets=enabled_targets(), text=text)
    _last_results = res.get("results") or []
    ok = bool(res.get("ok"))
    _write(last_ok=1 if ok else 0)
    return ok, summary(res)


def notify_risk(alert_type, symbol, value, threshold, extra="", async_=False, force=False, stock_name=""):
    """送一則風控通知到所有啟用中的目標。沒開行動訊號且沒 force 就不送。回 True／False（async_ 時回 True 表示已排入）。"""
    if not force and not is_push_armed():
        return False
    text = _text(alert_type, symbol, value, threshold, extra, stock_name)

    if async_:
        threading.Thread(target=send_text, args=(text,), daemon=True).start()
        return True
    return send_text(text)[0]
