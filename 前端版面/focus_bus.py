# -*- coding: utf-8 -*-
"""視窗間聯動：風控警示選代號時寫入本機暫存，戰情室輪詢後更新 Q2。不含帳密。"""
import json
import os
import tempfile
import time

_NAME = "course_student_q2_focus.json"


def _path():
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return os.path.join(base, _NAME)


def publish(symbol):
    sym = str(symbol or "").strip()
    if not sym:
        return
    payload = {"symbol": sym, "ts": time.time()}
    path = _path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    os.replace(tmp, path)


def read_latest(after_ts=0):
    path = _path()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return None
    ts = float(data.get("ts") or 0)
    if ts <= after_ts:
        return None
    return str(data.get("symbol") or "").strip(), ts
