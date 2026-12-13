# -*- coding: utf-8 -*-
"""
登入連接頁（學員版骨架）— 多來源並行連線 + 代號路由 + 功能視窗啟動區（tkinter）

四個連線槽：群益CFD、雪鴞、IB、群益證券／期貨。
所有連線皆為 Mock；帳號／密碼只存在畫面記憶體，不寫檔、不印 Log。

用法：
  python login_connector.py                 開啟視窗
  python login_connector.py --selftest      代號路由自我測試
  python login_connector.py --sandbox-demo  沙盒走完登入流程後結束
"""
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
COURSE_SKELETON = os.path.dirname(HERE)
FRONT_DIR = os.path.join(COURSE_SKELETON, "前端版面")
LISTS_DIR = os.path.join(COURSE_SKELETON, "自選名單")
DEMO_LIST = os.path.join(LISTS_DIR, "示範自選.txt")
WARROOM_PATH = os.path.join(FRONT_DIR, "warroom_layout.py")
LAB_PATH = os.path.join(FRONT_DIR, "open_lab_window.py")
RISK_PATH = os.path.join(FRONT_DIR, "open_risk_window.py")

for p in (HERE, FRONT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from mock_feeds import (  # noqa: E402
    ST_BUSY,
    ST_ERR,
    ST_IDLE,
    ST_OK,
    build_connectors,
)
from theme import (  # noqa: E402
    AMBER,
    AMBER_LIGHT,
    BG_BASE,
    BG_HEADER,
    BG_INPUT,
    BG_PANEL,
    BLUE,
    BORDER,
    BORDER_LIGHT,
    DOWN,
    FONT,
    MONO,
    TEXT_MAIN,
    TEXT_MUTED,
    UP,
)

STATUS_COLOR = {ST_IDLE: TEXT_MUTED, ST_BUSY: AMBER, ST_OK: DOWN, ST_ERR: UP}
PAD_X = 4
PAD_Y = 8

MKT_TW = "台股"
MKT_US = "美股"
MKT_CFD = "CFD"
MKT_FUT = "期貨"
MKT_UNKNOWN = "未知"
SRC_CGCFD = "群益CFD"
SRC_CGSK = "群益證券／期貨"
SRC_SNOW = "雪鴞"
SRC_IB = "IB"

MARKET_DEFAULT_SOURCE = {
    MKT_TW: SRC_CGSK,
    MKT_FUT: SRC_CGSK,
    MKT_US: SRC_IB,
    MKT_CFD: SRC_CGCFD,
    MKT_UNKNOWN: None,
}
HISTORY_SOURCE = SRC_SNOW

ROUTE_RULES = [
    ("CFD: 前綴", re.compile(r"^CFD:([A-Z0-9]{1,12})(?:\.CFD)?$"), MKT_CFD, lambda m: m.group(1) + ".CFD"),
    (".CFD 後綴", re.compile(r"^([A-Z0-9]{1,12})\.CFD$"), MKT_CFD, lambda m: m.group(1) + ".CFD"),
    ("FUT: 前綴", re.compile(r"^FUT:([A-Z0-9]{1,12})$"), MKT_FUT, lambda m: m.group(1)),
    ("期貨前綴 TX/MTX/TE/TF", re.compile(r"^((?:MTX|TX|TE|TF)F?(?:[A-L]\d{1,2}|[12])?)$"), MKT_FUT, lambda m: m.group(1)),
    (".F 後綴", re.compile(r"^([A-Z0-9]{1,8})\.F$"), MKT_FUT, lambda m: m.group(1)),
    (".TW/.TWO 後綴", re.compile(r"^(\d{4})\.TWO?$"), MKT_TW, lambda m: m.group(1)),
    ("4 碼數字", re.compile(r"^(\d{4})$"), MKT_TW, lambda m: m.group(1)),
    ("美股 class 股 (BRK.B)", re.compile(r"^([A-Z]{1,5}\.[A-Z])$"), MKT_US, lambda m: m.group(1)),
    ("3-5 英文字", re.compile(r"^([A-Z]{3,5})$"), MKT_US, lambda m: m.group(1)),
]

SLOT_SPECS = [
    dict(key="cgcfd", title=SRC_CGCFD, desc="CFD 即時報價與歷史 K（學員版為模擬連線）",
         fields=[("account", "帳號:", "text", "", 16), ("password", "密碼:", "secret", "", 16),
                 ("symbols", "訂閱商品:", "text", "NVDA.CFD,XAUUSD", 22)]),
    dict(key="snow", title=SRC_SNOW, desc="台股／美股歷史資料（學員版為模擬連線）",
         fields=[("account", "帳號(Email):", "text", "", 16), ("password", "密碼:", "secret", "", 16)]),
    dict(key="ib", title=SRC_IB, desc="美股報價（學員版為模擬連線；請自行填帳號與密碼）",
         fields=[("account", "帳號:", "text", "", 16), ("password", "密碼:", "secret", "", 16),
                 ("host", "Host:", "text", "127.0.0.1", 16), ("port", "Port:", "text", "7497", 8),
                 ("client_id", "Client ID:", "text", "10", 8)]),
    dict(key="cgsk", title=SRC_CGSK, desc="台股／國內期貨即時報價（學員版為模擬連線）",
         fields=[("account", "身分證字號:", "text", "", 16), ("password", "密碼:", "secret", "", 16),
                 ("symbols", "訂閱商品:", "text", "2330,TX00", 22)]),
]


def route_symbol(code):
    s = (code or "").strip().upper()
    for _name, rx, market, norm in ROUTE_RULES:
        m = rx.match(s)
        if m:
            return market, norm(m)
    return MKT_UNKNOWN, s


def source_for(market):
    return MARKET_DEFAULT_SOURCE.get(market), HISTORY_SOURCE


def load_demo_list(path=None):
    path = path or DEMO_LIST
    codes = []
    if not os.path.isfile(path):
        return codes
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            s = line.strip().lstrip("\ufeff")
            if not s or s.startswith("#"):
                continue
            tok = re.split(r"[\s,;，]+", s)[0]
            tok = re.sub(r"\.(TW|TWO|OTC|TSE)$", "", tok, flags=re.I)
            if tok and tok not in codes:
                codes.append(tok)
    return codes


class Slot:
    def __init__(self, spec, connector):
        self.spec = spec
        self.conn = connector
        self.vars = {}
        self.enabled = None
        self.busy = False
        self.connected = False
        self.lbl_status = None
        self.lbl_msg = None
        self.btn_connect = None
        self.btn_disconnect = None


class LoginConnectorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("登入連接頁（學員版骨架）")
        self.configure(bg=BG_BASE)
        self.geometry("1480x920+40+0")
        self.minsize(1100, 700)

        self.q = queue.Queue()
        self.warroom_proc = None
        self.lab_proc = None
        self.pool_proc = None
        self.risk_proc = None
        connectors = build_connectors()
        self.slots = {s["key"]: Slot(s, connectors[s["key"]]) for s in SLOT_SPECS}
        if os.environ.get("ALUMI_REAL") == "1":
            self.title("登入連接頁（真實資料：雪鴞＋群益）")
            for k, desc in (("snow", "填雪鴞 Email／密碼＝線上登入（第一次約 3～5 分鐘）；留空＝讀本機每日匯出"),
                            ("cgsk", "填身分證字號／密碼＝登入群益國內行情（唯讀不下單）；留空＝走行情中樞"),
                            ("cgcfd", "填群益CFD 帳號／密碼＝登入 TE API，回補美股 CFD／外匯／黃金歷史 K（唯讀不下單）")):
                if not getattr(self.slots[k].conn, "mock", True):
                    self.slots[k].spec = dict(self.slots[k].spec, desc=desc)

        self._setup_style()
        self._build_header()
        self._build_banner()
        self._build_slots()
        self._build_middle()
        self._build_log()
        self._log("登入連接頁已開啟。四個槽皆為模擬連線：群益CFD、雪鴞、IB、群益證券／期貨。請填帳號與密碼後按連線。", "info")
        self._update_route()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._poll_queue)

    def _setup_style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(
            "Dark.TCombobox", fieldbackground=BG_INPUT, background=BG_HEADER,
            foreground=TEXT_MAIN, arrowcolor=TEXT_MUTED, bordercolor=BORDER,
            lightcolor=BORDER, darkcolor=BORDER, selectbackground=BG_INPUT,
            selectforeground=TEXT_MAIN,
        )
        self.option_add("*TCombobox*Listbox.background", BG_INPUT)
        self.option_add("*TCombobox*Listbox.foreground", TEXT_MAIN)

    def _button(self, parent, text, command, accent=None, width=None):
        return tk.Button(
            parent, text=text, command=command, font=(FONT, 10, "bold"),
            fg=accent or "#ffffff", bg="#1a2234", activebackground="#26324d",
            activeforeground="#ffffff", disabledforeground="#4b566b",
            relief="flat", bd=0, padx=12, pady=4, cursor="hand2", width=width or 0,
            highlightbackground=BORDER_LIGHT, highlightthickness=1,
        )

    def _panel(self, parent, title):
        outer = tk.Frame(parent, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        if title:
            tk.Label(outer, text=title, bg=BG_PANEL, fg=TEXT_MAIN,
                     font=(FONT, 10, "bold")).pack(anchor="w", padx=8, pady=(6, 2))
        return outer

    def _entry(self, parent, var, width, secret=False):
        return tk.Entry(
            parent, textvariable=var, width=width, show="*" if secret else "",
            font=(MONO, 10), fg=TEXT_MAIN, bg=BG_INPUT, insertbackground=TEXT_MAIN,
            relief="flat", highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=BLUE,
        )

    def _account_entry(self, parent, var, width):
        wrap = tk.Frame(parent, bg=BG_PANEL)
        ent = self._entry(wrap, var, width, secret=True)
        ent.pack(side="left")
        shown = [False]

        def toggle():
            shown[0] = not shown[0]
            ent.config(show="" if shown[0] else "*")
            btn.config(text="✕" if shown[0] else "👁")

        btn = tk.Button(
            wrap, text="👁", command=toggle, font=(FONT, 9),
            fg=TEXT_MUTED, bg=BG_PANEL, activebackground=BG_INPUT,
            activeforeground=TEXT_MAIN, relief="flat", bd=0, padx=4, pady=0,
            cursor="hand2", highlightthickness=0,
        )
        btn.pack(side="left", padx=(4, 0))
        return wrap

    def _build_header(self):
        header = tk.Frame(self, bg=BG_HEADER, highlightbackground=BORDER, highlightthickness=1)
        header.pack(side="top", fill="x")
        tk.Label(header, text="登入連接頁", bg=BG_HEADER, fg="#ffffff",
                 font=(FONT, 13, "bold")).pack(side="left", padx=PAD_X + 8, pady=6)
        tk.Label(
            header, text="多來源並行連線（學員版模擬：群益CFD、雪鴞、IB、群益證券／期貨）",
            bg=BG_HEADER, fg=TEXT_MUTED, font=(FONT, 9),
        ).pack(side="left", padx=4)
        self.btn_all_off = self._button(header, "全部中斷", self._disconnect_all)
        self.btn_all_off.pack(side="right", padx=(0, PAD_X + 8), pady=6)
        self.btn_all_on = self._button(header, "全部連線", self._connect_all, accent=AMBER_LIGHT)
        self.btn_all_on.pack(side="right", padx=6, pady=6)

    def _build_banner(self):
        self.banner_var = tk.StringVar(value="")
        self.banner = tk.Label(
            self, textvariable=self.banner_var, bg=BG_BASE, fg=UP,
            font=(FONT, 10, "bold"), anchor="w", justify="left",
        )
        self.banner.pack(side="top", fill="x", padx=PAD_X + 8, pady=(6, 0))

    def _show_error(self, text):
        self.banner_var.set("⚠ " + text)
        self._log(text, "err")

    def _clear_error(self):
        self.banner_var.set("")

    def _build_slots(self):
        grid = tk.Frame(self, bg=BG_BASE)
        grid.pack(side="top", fill="x", padx=PAD_X + 4, pady=(PAD_Y // 2, 0))
        grid.columnconfigure(0, weight=1, uniform="slot")
        grid.columnconfigure(1, weight=1, uniform="slot")
        for i, spec in enumerate(SLOT_SPECS):
            slot = self.slots[spec["key"]]
            card = self._panel(grid, None)
            card.grid(row=i // 2, column=i % 2, sticky="nsew", padx=PAD_X, pady=PAD_X)
            self._build_one_slot(card, slot)

    def _build_one_slot(self, card, slot):
        spec = slot.spec
        top = tk.Frame(card, bg=BG_PANEL)
        top.pack(fill="x", padx=8, pady=(6, 0))
        slot.enabled = tk.BooleanVar(value=True)
        tk.Checkbutton(
            top, text="啟用", variable=slot.enabled, bg=BG_PANEL, fg=TEXT_MUTED,
            activebackground=BG_PANEL, activeforeground=TEXT_MAIN, selectcolor=BG_INPUT,
            font=(FONT, 9), bd=0, highlightthickness=0,
        ).pack(side="left")
        tk.Label(top, text=spec["title"], bg=BG_PANEL, fg="#ffffff",
                 font=(FONT, 11, "bold")).pack(side="left", padx=(6, 0))
        slot.lbl_status = tk.Label(
            top, text=ST_IDLE, bg=BG_PANEL, fg=STATUS_COLOR[ST_IDLE], font=(FONT, 10, "bold"),
        )
        slot.lbl_status.pack(side="right")
        tk.Label(
            card, text=spec["desc"], bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 9), anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 2))

        form = tk.Frame(card, bg=BG_PANEL)
        form.pack(fill="x", padx=8, pady=2)
        for r, (k, label, kind, default, width) in enumerate(spec["fields"]):
            tk.Label(
                form, text=label, bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 9),
                anchor="e", width=12,
            ).grid(row=r, column=0, padx=4, pady=2, sticky="e")
            var = tk.StringVar(value=default)
            if k == "account":
                self._account_entry(form, var, width).grid(row=r, column=1, padx=4, pady=2, sticky="w")
            else:
                self._entry(form, var, width, secret=(kind == "secret")).grid(
                    row=r, column=1, padx=4, pady=2, sticky="w",
                )
            slot.vars[k] = var

        btns = tk.Frame(card, bg=BG_PANEL)
        btns.pack(fill="x", padx=8, pady=(4, 2))
        key = spec["key"]
        slot.btn_connect = self._button(btns, "連線", lambda k=key: self._connect_one(k))
        slot.btn_connect.pack(side="left")
        slot.btn_disconnect = self._button(btns, "中斷", lambda k=key: self._disconnect_one(k))
        slot.btn_disconnect.pack(side="left", padx=(8, 0))
        slot.btn_disconnect.config(state="disabled")
        tk.Label(
            btns, text="學員版不儲存帳密", bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 8),
        ).pack(side="left", padx=(12, 0))
        slot.lbl_msg = tk.Label(
            card, text="", bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 9),
            anchor="w", justify="left", wraplength=520,
        )
        slot.lbl_msg.pack(fill="x", padx=10, pady=(0, 6))

    def _build_middle(self):
        mid = tk.Frame(self, bg=BG_BASE)
        mid.pack(side="top", fill="x", padx=PAD_X + 4, pady=(0, 0))
        mid.columnconfigure(0, weight=1, uniform="mid")
        mid.columnconfigure(1, weight=1, uniform="mid")

        route = self._panel(mid, "代號路由測試（輸入代號，看會走哪個市場／來源）")
        route.grid(row=0, column=0, sticky="nsew", padx=PAD_X, pady=PAD_X)
        row = tk.Frame(route, bg=BG_PANEL)
        row.pack(fill="x", padx=8, pady=2)
        tk.Label(row, text="代號:", bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 9)).pack(side="left", padx=4)
        self.route_var = tk.StringVar(value="2330.TW")
        ent = self._entry(row, self.route_var, 18)
        ent.pack(side="left", padx=4)
        ent.bind("<Return>", lambda e: self._update_route())
        self.route_var.trace_add("write", lambda *a: self._update_route())
        self.route_result = tk.Label(
            route, text="", bg=BG_PANEL, fg=TEXT_MAIN, font=(FONT, 10, "bold"),
            anchor="w", justify="left",
        )
        self.route_result.pack(fill="x", padx=10, pady=(2, 0))
        hint = "規則（由上而下，先符合先用）：" + "｜".join(r[0] for r in ROUTE_RULES)
        tk.Label(
            route, text=hint, bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 8),
            anchor="w", justify="left", wraplength=560,
        ).pack(fill="x", padx=10, pady=(2, 6))
        self._build_list_widget(route)

        launch = self._panel(mid, "功能視窗")
        launch.grid(row=0, column=1, sticky="new", padx=PAD_X, pady=PAD_X)
        lrow = tk.Frame(launch, bg=BG_PANEL)
        lrow.pack(fill="x", padx=8, pady=(4, 2))
        self.btn_warroom = self._button(lrow, "戰情室", self._open_warroom, accent="#ffffff", width=12)
        self.btn_warroom.pack(side="left", padx=(0, 8), ipady=6)
        self.btn_lab = self._button(lrow, "研究室", lambda: self._open_lab("report"), accent="#ffffff", width=12)
        self.btn_lab.pack(side="left", padx=(0, 8), ipady=6)
        self.btn_pool = self._button(lrow, "策略股池", lambda: self._open_lab("pool"), accent="#ffffff", width=12)
        self.btn_pool.pack(side="left", padx=(0, 8), ipady=6)
        self.btn_risk = self._button(lrow, "風控警示", self._open_risk, accent="#ffffff", width=12)
        self.btn_risk.pack(side="left", padx=(0, 8), ipady=6)
        tk.Label(
            launch,
            text="「戰情室」「研究室」「策略股池」「風控警示」各開獨立視窗。研究室為個股分析與八區報告外皮（不含封裝 Skill）。",
            bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 8), anchor="w", justify="left", wraplength=520,
        ).pack(fill="x", padx=10, pady=(2, 6))

    def _build_list_widget(self, parent):
        tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", padx=8, pady=(0, 4))
        head = tk.Frame(parent, bg=BG_PANEL)
        head.pack(fill="x", padx=8)
        tk.Label(head, text="示範自選清單", bg=BG_PANEL, fg=TEXT_MAIN,
                 font=(FONT, 10, "bold")).pack(side="left", padx=(0, 8))
        self.list_count = tk.Label(head, text="", bg=BG_PANEL, fg=AMBER_LIGHT, font=(FONT, 9, "bold"))
        self.list_count.pack(side="left", padx=8)

        body = tk.Frame(parent, bg=BG_PANEL)
        body.pack(fill="x", padx=8, pady=(4, 6))
        lf = tk.Frame(body, bg=BG_PANEL)
        lf.pack(side="left")
        self.list_box = tk.Listbox(
            lf, height=4, width=14, font=(MONO, 10), bg=BG_INPUT, fg=TEXT_MAIN,
            selectbackground="#1d2c55", selectforeground="#ffffff",
            relief="flat", highlightthickness=1, highlightbackground=BORDER,
            activestyle="none", exportselection=False,
        )
        lsb = tk.Scrollbar(lf, command=self.list_box.yview)
        self.list_box.configure(yscrollcommand=lsb.set)
        self.list_box.pack(side="left")
        lsb.pack(side="left", fill="y")
        self.list_box.bind("<<ListboxSelect>>", self._on_list_pick)
        self.list_info = tk.Label(
            body, text="", bg=BG_PANEL, fg=TEXT_MUTED, font=(FONT, 8),
            anchor="nw", justify="left", wraplength=330,
        )
        self.list_info.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self._reload_lists()

    def _reload_lists(self):
        codes = load_demo_list()
        self.list_box.delete(0, "end")
        for c in codes:
            self.list_box.insert("end", c)
        self.list_count.config(text="%d 檔" % len(codes))
        self.list_info.config(
            text="檔案：示範自選.txt（唯讀教學清單）\n點一個代號，會填入上方「代號」框看路由。",
            fg=TEXT_MUTED,
        )

    def _on_list_pick(self, _event=None):
        sel = self.list_box.curselection()
        if sel:
            self.route_var.set(self.list_box.get(sel[0]))

    def _build_log(self):
        box = self._panel(self, "訊息 Log")
        box.pack(side="top", fill="both", expand=True, padx=PAD_X + 8, pady=(PAD_X, PAD_Y))
        inner = tk.Frame(box, bg=BG_PANEL)
        inner.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.log_text = tk.Text(
            inner, height=10, bg=BG_INPUT, fg=TEXT_MAIN, font=(MONO, 9),
            relief="flat", wrap="word", state="disabled",
            highlightthickness=1, highlightbackground=BORDER,
        )
        sb = tk.Scrollbar(inner, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        self.log_text.tag_config("err", foreground=UP)
        self.log_text.tag_config("ok", foreground=DOWN)
        self.log_text.tag_config("info", foreground=TEXT_MUTED)
        self.log_text.tag_config("warn", foreground=AMBER_LIGHT)

    def _log(self, text, level="info"):
        self.log_text.config(state="normal")
        self.log_text.insert("end", "[%s] %s\n" % (time.strftime("%H:%M:%S"), text), level)
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _update_route(self):
        code = self.route_var.get()
        market, norm = route_symbol(code)
        primary, history = source_for(market)
        if market == MKT_UNKNOWN:
            self.route_result.config(text="市場：未知（%s）— 沒有符合的路由規則" % (norm or "空白"), fg=AMBER_LIGHT)
            return
        self.route_result.config(
            text="市場：%s　正規化：%s　報價來源：%s　歷史／籌碼：%s" % (market, norm, primary, history),
            fg=TEXT_MAIN,
        )

    def _snapshot(self, slot):
        return {k: v.get() for k, v in slot.vars.items()}

    def _set_status(self, slot, status, msg=""):
        tag = "（模擬）" if status == ST_OK and getattr(slot.conn, "mock", True) else ""
        slot.lbl_status.config(text=status + tag, fg=STATUS_COLOR[status])
        slot.lbl_msg.config(text=msg, fg=UP if status == ST_ERR else TEXT_MUTED)
        slot.connected = (status == ST_OK)
        slot.btn_connect.config(state="disabled" if (slot.busy or slot.connected) else "normal")
        slot.btn_disconnect.config(state="normal" if (slot.connected and not slot.busy) else "disabled")

    def _connect_one(self, key):
        slot = self.slots[key]
        if slot.busy or slot.connected:
            return False
        params = self._snapshot(slot)
        err = slot.conn.validate(params)
        if err:
            self._set_status(slot, ST_ERR, err)
            self._show_error(err)
            return False
        slot.busy = True
        self._set_status(slot, ST_BUSY, "連線中…")
        self._log("%s：開始連線" % slot.conn.name, "info")
        threading.Thread(target=self._worker, args=(key, "connect", params), daemon=True).start()
        return True

    def _disconnect_one(self, key):
        slot = self.slots[key]
        if slot.busy or not slot.connected:
            return
        slot.busy = True
        self._set_status(slot, ST_BUSY, "中斷中…")
        threading.Thread(target=self._worker, args=(key, "disconnect", None), daemon=True).start()

    def _connect_all(self):
        self._clear_error()
        enabled = [k for k, s in self.slots.items() if s.enabled.get()]
        if not enabled:
            self._show_error("沒有啟用任何來源，請先勾選至少一個「啟用」")
            return
        started = sum(1 for k in enabled if self._connect_one(k))
        self._log("全部連線：啟用 %d 個來源，同時啟動 %d 個" % (len(enabled), started), "info")

    def _disconnect_all(self):
        for k in self.slots:
            self._disconnect_one(k)

    def _worker(self, key, action, params):
        conn = self.slots[key].conn
        try:
            if action == "connect":
                status, msg = conn.connect(params)
            else:
                status, msg = conn.disconnect()
        except Exception as e:  # noqa: BLE001
            status, msg = ST_ERR, "%s: %s" % (type(e).__name__, e)
        self.q.put((key, action, status, msg))

    def _poll_queue(self):
        try:
            while True:
                key, action, status, msg = self.q.get_nowait()
                slot = self.slots[key]
                slot.busy = False
                self._set_status(slot, status, msg)
                if status == ST_ERR:
                    self._show_error("%s：%s" % (slot.conn.name, msg))
                else:
                    if action == "connect" and status == ST_OK:
                        self._clear_error()
                    self._log("%s：%s" % (slot.conn.name, msg), "ok" if status == ST_OK else "info")
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _spawn(self, path, extra_args=None, cwd=None):
        py = os.path.join(os.path.dirname(sys.executable), "python.exe")
        if not os.path.isfile(py):
            py = sys.executable
        cmd = [py, "-B", "-X", "utf8", path]
        if extra_args:
            cmd.extend(extra_args)
        return subprocess.Popen(cmd, cwd=cwd or os.path.dirname(path))

    def _open_warroom(self):
        if self.warroom_proc is not None and self.warroom_proc.poll() is None:
            self._log("戰情室已經開著（PID %d）" % self.warroom_proc.pid, "warn")
            return
        if not os.path.isfile(WARROOM_PATH):
            self._show_error("找不到戰情室檔案")
            return
        self.warroom_proc = self._spawn(WARROOM_PATH)
        self._clear_error()
        self._log("已開啟戰情室（新視窗，PID %d）" % self.warroom_proc.pid, "ok")

    def _open_lab(self, view="report"):
        if view == "pool":
            slot, label = "pool_proc", "策略股池"
        else:
            slot, label = "lab_proc", "研究室"
        proc = getattr(self, slot, None)
        if proc is not None and proc.poll() is None:
            self._log("%s已經開著（PID %d）" % (label, proc.pid), "warn")
            return
        if not os.path.isfile(LAB_PATH):
            self._show_error("找不到研究室檔案")
            return
        started = self._spawn(LAB_PATH, extra_args=["--view", view], cwd=FRONT_DIR)
        setattr(self, slot, started)
        self._clear_error()
        self._log("已開啟%s（新視窗，PID %d）" % (label, started.pid), "ok")

    def _open_risk(self):
        if self.risk_proc is not None and self.risk_proc.poll() is None:
            self._log("風控警示已經開著（PID %d）" % self.risk_proc.pid, "warn")
            return
        if not os.path.isfile(RISK_PATH):
            self._show_error("找不到風控警示檔案")
            return
        self.risk_proc = self._spawn(RISK_PATH, cwd=FRONT_DIR)
        self._clear_error()
        self._log("已開啟風控警示（新視窗，PID %d）" % self.risk_proc.pid, "ok")

    def _on_close(self):
        for slot in self.slots.values():
            if slot.connected:
                try:
                    slot.conn.disconnect()
                except Exception:
                    pass
        if os.environ.get("ALUMI_REAL") == "1":
            try:
                import bridge as _bridge          # 真實模式：關掉群益／雪鴞工作程式（含還在登入中的）
                if _bridge._bridge is not None:
                    _bridge._bridge.shutdown()
            except Exception:
                pass
        self.destroy()

    def visible_slot_titles(self):
        return [s["title"] for s in SLOT_SPECS]

    def field_keys(self, key):
        return list(self.slots[key].vars.keys())


def _self_test():
    cases = [
        ("2330", (MKT_TW, "2330")),
        ("2330.TW", (MKT_TW, "2330")),
        ("NVDA", (MKT_US, "NVDA")),
        ("NVDA.CFD", (MKT_CFD, "NVDA.CFD")),
        ("CFD:TSLA", (MKT_CFD, "TSLA.CFD")),
        ("TXF", (MKT_FUT, "TXF")),
        ("BRK.B", (MKT_US, "BRK.B")),
        ("", (MKT_UNKNOWN, "")),
    ]
    for code, expected in cases:
        got = route_symbol(code)
        assert got == expected, "route_symbol(%r) = %r，預期 %r" % (code, got, expected)
    assert source_for(MKT_TW) == (SRC_CGSK, SRC_SNOW)
    assert source_for(MKT_FUT)[0] == SRC_CGSK
    assert source_for(MKT_US)[0] == SRC_IB
    assert source_for(MKT_CFD)[0] == SRC_CGCFD
    keys = [s["key"] for s in SLOT_SPECS]
    titles = [s["title"] for s in SLOT_SPECS]
    assert keys == ["cgcfd", "snow", "ib", "cgsk"]
    assert "kgi" not in keys
    assert all("凱" not in t and "kgi" not in t.lower() for t in titles)
    for spec in SLOT_SPECS:
        keys = [f[0] for f in spec["fields"]]
        defaults = {f[0]: f[3] for f in spec["fields"]}
        assert "account" in keys and "password" in keys, spec["key"]
        assert defaults["account"] == "" and defaults["password"] == "", spec["key"]
    codes = load_demo_list()
    assert "2330" in codes
    print("OK（路由自我測試 %d 組＋槽位／欄位檢查通過）" % len(cases))


def _wait_slot(app, key, timeout=4.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.update()
        if app.slots[key].connected and not app.slots[key].busy:
            return True
        if app.slots[key].lbl_status.cget("text").startswith(ST_ERR) and not app.slots[key].busy:
            return False
        time.sleep(0.05)
    return app.slots[key].connected


def _sandbox_demo():
    os.environ.setdefault("TK_SILENCE_DEPRECATION", "1")
    app = LoginConnectorApp()
    app.withdraw()
    app.update()
    try:
        titles = app.visible_slot_titles()
        assert SRC_SNOW in titles and SRC_CGCFD in titles and SRC_IB in titles and SRC_CGSK in titles
        assert all("凱" not in t for t in titles)
        for key in ("cgcfd", "snow", "ib", "cgsk"):
            keys = app.field_keys(key)
            assert "account" in keys and "password" in keys, key
            assert app.slots[key].vars["account"].get() == ""
            assert app.slots[key].vars["password"].get() == ""

        assert app._connect_one("snow") is False
        assert "不可空白" in app.banner_var.get()

        dummy = "sandbox-placeholder"
        app.slots["snow"].vars["account"].set("student@example.com")
        app.slots["snow"].vars["password"].set(dummy)
        app.slots["cgcfd"].vars["account"].set("demo-account")
        app.slots["cgcfd"].vars["password"].set(dummy)
        app.slots["ib"].vars["account"].set("demo-account")
        app.slots["ib"].vars["password"].set(dummy)
        app.slots["cgsk"].vars["account"].set("A123456789")
        app.slots["cgsk"].vars["password"].set(dummy)
        assert app._connect_one("snow") is True
        assert app._connect_one("cgcfd") is True
        assert app._connect_one("ib") is True
        assert app._connect_one("cgsk") is True
        for key in ("snow", "cgcfd", "ib", "cgsk"):
            assert _wait_slot(app, key), "%s 模擬連線逾時" % key

        log = app.log_text.get("1.0", "end")
        assert dummy not in log
        assert "student@example.com" not in log
        assert "A123456789" not in log
        assert os.path.isfile(WARROOM_PATH) and os.path.isfile(LAB_PATH) and os.path.isfile(RISK_PATH)
        assert callable(app._open_risk) and app.btn_risk is not None
        print("OK（沙盒登入流程：空白拒絕、四槽模擬連線、帳密未進 Log、可開風控）")
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        _self_test()
        return
    if "--sandbox-demo" in args:
        _self_test()
        _sandbox_demo()
        return
    LoginConnectorApp().mainloop()


if __name__ == "__main__":
    main()
