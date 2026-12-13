# -*- coding: utf-8 -*-
"""
資料中繼（在登入連接頁的程式裡跑）：
  - 管理兩支工作程式：worker_skcom.py（系統 Python）、worker_owl.py（雪鴞的 Python）
  - 開一個只聽 127.0.0.1 的小服務，讓戰情室／研究室（不同程式）來拿 K 線
    位址與通行碼放在環境變數 ALUMI_BRIDGE，只有登入頁開出來的子視窗看得到

帳密：面板上輸入 → 經 stdin 管道交給工作程式 → 登入完就刪；這裡不保存、不寫檔、不寫 log。
"""
import itertools
import json
import os
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
NOWIN = 0x08000000


class Worker:
    def __init__(self, name, python, script, cwd, env=None):
        self.name, self.python, self.script, self.cwd, self.env = name, python, script, cwd, env
        self.proc = None
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        self.logged_in = False

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.alive():
            return
        if not os.path.isfile(self.python):
            raise RuntimeError("找不到 %s 的 Python：%s" % (self.name, self.python))
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        for k in ("ALUMI_REAL", "ALUMI_BRIDGE", "VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
            env.pop(k, None)
        env.update(self.env or {})
        self.proc = subprocess.Popen([self.python, "-X", "utf8", self.script], cwd=self.cwd, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     creationflags=NOWIN, text=True, encoding="utf-8", bufsize=1)

    def ask(self, payload, timeout=120):
        """送一個指令、等同 id 的回覆。逾時就關掉工作程式（避免之後回覆錯位）。"""
        with self.lock:
            if not self.alive():
                raise RuntimeError("%s 工作程式沒有在跑" % self.name)
            rid = next(self.ids)
            payload = dict(payload, id=rid)
            box = {}

            def read():
                for line in self.proc.stdout:
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if obj.get("id") == rid:
                        box["r"] = obj
                        return

            t = threading.Thread(target=read, daemon=True)
            t.start()
            self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
            payload.clear()
            t.join(timeout)
            if "r" not in box:
                self.stop()
                raise RuntimeError("%s 回應逾時（%d 秒）" % (self.name, timeout))
            return box["r"]

    def login(self, user, pwd, timeout, **extra):
        self.start()
        r = self.ask(dict(extra, cmd="login", user=user, pwd=pwd), timeout=timeout)
        self.logged_in = bool(r.get("ok"))
        return r

    def stop(self):
        self.logged_in = False
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            if p.poll() is None:
                p.stdin.write('{"cmd":"quit"}\n')
                p.stdin.flush()
                p.wait(20)                 # 群益CFD 要先 logout，給它時間
        except Exception:  # noqa: BLE001
            pass
        if p.poll() is None:
            p.kill()


class Bridge:
    def __init__(self, cfg):
        self.cfg = cfg
        self.skcom = Worker("群益", cfg["skcom_python"], os.path.join(HERE, "worker_skcom.py"), HERE,
                            env={"ALUMI_SKBOT": cfg["skcom_bot"], "ALUMI_SKCOM_DLL": cfg["skcom_dll"]})
        self.owl = Worker("雪鴞", cfg["owl_python"], os.path.join(HERE, "worker_owl.py"), cfg["owl_home"])
        self.cfd = Worker("群益CFD", cfg["skcom_python"], os.path.join(HERE, "worker_cfd.py"), cfg["cfd_bot"],
                          env={"ALUMI_CFDBOT": cfg["cfd_bot"]})
        self.token = secrets.token_hex(16)
        self.server = None

    # ------------------------------------------------------------ 資料
    def bars(self, kind, sym, interval, count):
        """回傳 [[time, o, h, l, c, v], ...]；工作程式沒登入或沒資料回 None（呼叫端改用本機檔案）。"""
        try:
            # 群益CFD：美股 CFD、外匯、黃金的日 K 與 5 分 K
            # （12/12 修：worker_cfd 改固定區間分頁＋60 秒總時限，不會再卡住；這裡等 90 秒）
            if kind == "us" and self.cfd.logged_in:
                if interval == "day":
                    q = {"cmd": "bars", "code": sym, "res": "1D", "days": max(int(count * 1.5), 30)}
                else:
                    q = {"cmd": "bars", "code": sym, "res": "5m", "days": 6}
                r = self.cfd.ask(q, 90)
                if r.get("ok") and r.get("bars"):
                    return r["bars"][-count:] if interval == "day" else r["bars"]
            if interval == "day":
                if kind in ("tw", "us") and self.owl.logged_in:
                    r = self.owl.ask({"cmd": "bars", "code": sym, "market": kind, "count": count}, 120)
                    if r.get("ok") and r.get("bars"):
                        return r["bars"]
                if kind in ("tw", "fut") and self.skcom.logged_in:
                    r = self.skcom.ask({"cmd": "kline", "code": sym, "kind": "day", "days": count}, 120)
                    if r.get("ok") and r.get("bars"):
                        return r["bars"][-count:]
            elif kind in ("tw", "fut") and self.skcom.logged_in:
                r = self.skcom.ask({"cmd": "kline", "code": sym, "kind": "min", "minutes": 5,
                                    "days": 3 if kind == "fut" else 6}, 120)
                if r.get("ok") and r.get("bars"):
                    return r["bars"]
        except Exception as e:  # noqa: BLE001
            print("[資料中繼] %s %s：%s" % (sym, interval, e), file=sys.stderr)
        return None

    def positions(self):
        """群益帳務原始資料（未平倉／庫存）；沒登入回 None。"""
        if not self.skcom.logged_in:
            return None
        try:
            r = self.skcom.ask({"cmd": "positions"}, 90)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": str(e)}
        return r

    # ------------------------------------------------------------ 本機服務
    def serve(self):
        if self.server:
            return
        bridge = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def do_GET(self):
                u = urlparse(self.path)
                if u.path not in ("/bars", "/positions") or self.headers.get("X-Alumi") != bridge.token:
                    self.send_response(403)
                    self.end_headers()
                    return
                if u.path == "/positions":
                    body = json.dumps({"positions": bridge.positions()}, ensure_ascii=False).encode("utf-8")
                else:
                    qs = {k: v[0] for k, v in parse_qs(u.query).items()}
                    got = bridge.bars(qs.get("kind", ""), qs.get("sym", ""), qs.get("interval", "day"),
                                      int(qs.get("count", "260")))
                    body = json.dumps({"bars": got}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        class OnlyOne(ThreadingHTTPServer):
            allow_reuse_address = False
            daemon_threads = True

        self.server = OnlyOne(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        os.environ["ALUMI_BRIDGE"] = "%d:%s" % (self.server.server_address[1], self.token)

    def shutdown(self):
        self.skcom.stop()
        self.owl.stop()
        self.cfd.stop()
        if self.server:
            self.server.shutdown()


_bridge = None


def get(cfg):
    global _bridge
    if _bridge is None:
        _bridge = Bridge(cfg)
        _bridge.serve()
    return _bridge
