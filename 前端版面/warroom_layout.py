# -*- coding: utf-8 -*-
"""
四大區塊戰情室（學員版）— 對齊正式版 WarroomApp 架構：
  Q1 在倉總表　Q2 風控矩陣 + 價格溫度計 + K 線（q2_chart mock pack，週K由日K合成）
  Q3 自選股　　Q4 市場熱力圖
點 Q1／Q3／Q4 帶入 Q2（keep_q2_interval）。無雪鴞／凱基／真實帳密。
"""
import ctypes as _ctypes
try:  # WebView2 要求主執行緒是 STA，要在載入 pythonnet（tkwebview2）之前設定
    _ctypes.windll.ole32.CoInitializeEx(None, 2)
except Exception:
    pass
import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import heatmap_q3  # noqa: E402
import q2_chart  # noqa: E402
from theme import (  # noqa: E402
    AMBER,
    AMBER_LIGHT,
    BG_BASE,
    BG_HEADER,
    BG_INPUT,
    BG_PANEL,
    BLUE,
    BLUE_TAG,
    BORDER,
    BORDER_LIGHT,
    DOWN,
    FLAT,
    FONT,
    MONO,
    ROW_SELECTED,
    TEXT_MAIN,
    TEXT_MUTED,
    UP,
)

try:
    import focus_bus
except Exception:
    focus_bus = None

PAD_X, PAD_Y = 4, 8
Q2_INTERVALS = q2_chart.Q2_INTERVALS
RISK_PATH = os.path.join(HERE, "open_risk_window.py")

OPEN_10 = [
    ("2330", "台積電", "LONG", 2000, 980.00, 1025.00, 1100.00, 950.00),
    ("2317", "鴻海", "LONG", 5000, 185.00, 192.50, 215.00, 175.00),
    ("2454", "聯發科", "LONG", 1000, 1280.00, 1255.00, 1400.00, 1200.00),
    ("2308", "台達電", "LONG", 800, 370.00, 388.00, 420.00, 350.00),
    ("NVDA.CFD", "輝達", "LONG", 100, 138.00, 141.20, 145.00, 134.50),
    ("TSLA.CFD", "特斯拉", "LONG", 80, 335.00, 344.50, 355.00, 325.00),
    ("AAPL.CFD", "蘋果", "LONG", 150, 226.00, 227.40, 234.00, 221.00),
    ("MSFT.CFD", "微軟", "LONG", 60, 422.00, 419.50, 435.00, 414.00),
]

WATCH_30 = [
    ("01", "2330", "台積電", 1025.0, 1.49, 980, 1040, 1030, 94, "突破觀察"),
    ("02", "2317", "鴻海", 192.5, 2.12, 185, 195, 190, 88, "量增攻擊"),
    ("03", "2454", "聯發科", 1255.0, -1.18, 1240, 1280, 1248, 64, "回測支撐"),
    ("04", "2308", "台達電", 388.0, 0.65, 370, 392, 390, 86, "穩步墊高"),
    ("05", "2881", "富邦金", 91.2, 0.00, 90, 92, 92, 70, "盤整待變"),
    ("06", "0050", "元大台灣50", 195.8, 0.93, 190, 198, 197, 82, "多頭排列"),
    ("07", "NVDA.CFD", "輝達", 141.2, 2.85, 138, 145, 144, 96, "強勢創高"),
    ("08", "AAPL.CFD", "蘋果", 227.4, -0.42, 221, 234, 226, 72, "區間上緣"),
]


def _apply_real_data():
    """真實模式（ALUMI_REAL=1）：Q3 自選換成最近交易日真實收盤（多一列台指期近月，沒有真實資料的標的不列），
    Q4 熱力圖換成雪鴞台股市值前 80 大，Q1 在倉由群益帳務填入。"""
    global WATCH_30
    try:
        import mock_data
        if not getattr(mock_data, "REAL_MODE", False):
            return False
        import real_data
    except Exception:
        return False
    rows, base = [], {r[1]: r for r in WATCH_30}
    for code in [r[1] for r in WATCH_30] + ["TX00"]:
        q = real_data.quote(code)
        b = base.get(code)
        if not q:
            continue                      # 真實模式不放示範資料
        name = real_data.name_of(code, b[2] if b else code)
        rows.append(("%02d" % (len(rows) + 1), code, name, round(q["close"], 2), q["pct"],
                     round(q["low"], 2), round(q["high"], 2), round(q["close"], 2), 0, "收盤 " + q["date"][5:]))
    WATCH_30 = rows
    return True


def _real_heat_rows(rows):
    try:
        import mock_data
        if not getattr(mock_data, "REAL_MODE", False):
            return rows
        import real_data
    except Exception:
        return rows
    try:
        tw = real_data.tw_heat_rows()
        if tw:
            return tw                     # 台股市值前 80 大（雪鴞），取代美股示範資料
    except Exception as exc:  # noqa: BLE001
        print("[真實資料] 台股熱力圖讀取失敗：%s" % exc)
    return []


REAL_MODE = _apply_real_data()
if REAL_MODE:
    OPEN_10 = []                          # Q1 改由群益帳務填入（開窗後背景查詢）


def keep_q2_interval(current):
    return q2_chart.keep_q2_interval(current)


def match_open_row(sym, rows=None):
    rows = OPEN_10 if rows is None else rows
    raw = (sym or "").strip().upper()
    for row in rows:
        if str(row[0]).upper() == raw:
            return row
    return None


def _cfg_tree(style_name="Dark.Treeview"):
    st = ttk.Style()
    st.theme_use("clam")
    st.configure(style_name, background=BG_PANEL, foreground=TEXT_MAIN,
                 fieldbackground=BG_PANEL, borderwidth=0, rowheight=24, font=(FONT, 9))
    st.configure(style_name + ".Heading", background=BG_HEADER, foreground=TEXT_MUTED,
                 borderwidth=0, font=(FONT, 9, "bold"))
    st.map(style_name, background=[("selected", ROW_SELECTED)])


class WarroomApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("四大區塊戰情室" + ("（真實資料：群益帳務＋行情、雪鴞）" if REAL_MODE else ""))
        self.configure(bg=BG_BASE)
        try:
            self.state("zoomed")
        except Exception:
            self.geometry("1400x800")

        _cfg_tree()
        self.q2_chart_fetch = q2_chart.ChartFetcher()
        self.q2_interval = tk.StringVar(value="day")
        self._q2_keep_kind = "day"
        self._q2_paint_token = 0
        self.q2_focus_sym = "2330"
        self.q2_chart_mode = True
        self._q2_levels = {}
        self._focus_ts = 0
        self.q2_web = None
        self._q2_html_ready = False
        self._q2_page_sym = None
        self._q2_web_error = ""
        self._name_map = {r[0]: r[1] for r in OPEN_10}
        for w in WATCH_30:
            self._name_map[w[1]] = w[2]

        self._build_header()
        self._build_body()
        self._focus_q2_symbol("2330")
        self.after(400, self._poll_focus_bus)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _button(self, parent, text, command, **kw):
        return tk.Button(
            parent, text=text, command=command, font=(FONT, 9, "bold"),
            fg="#ffffff", bg="#1a2234", activebackground="#26324d",
            activeforeground="#ffffff", relief="flat", bd=0, padx=8, pady=1,
            cursor="hand2", highlightbackground=BORDER_LIGHT, highlightthickness=1, **kw)

    def _build_header(self):
        header = tk.Frame(self, bg=BG_HEADER, highlightbackground=BORDER, highlightthickness=1)
        header.pack(side="top", fill="x")
        tk.Label(header, text="四大區塊戰情室", bg=BG_HEADER, fg="#ffffff",
                 font=(FONT, 13, "bold")).pack(side="left", padx=12, pady=8)
        tk.Label(header, text=("TradingView Lightweight Charts（真實資料，週K由日K合成）" if REAL_MODE else "TradingView Lightweight Charts（mock，週K由日K合成）"), bg=BG_HEADER, fg=TEXT_MUTED,
                 font=(FONT, 9)).pack(side="left")
        self._button(header, "風控警示", self._open_risk).pack(side="right", padx=12, pady=6)

    def _quadrant(self, parent, tag, tag_fg, title, border):
        box = tk.Frame(parent, bg=BG_PANEL, highlightbackground=border, highlightthickness=1)
        bar = tk.Frame(box, bg=BG_HEADER)
        bar.pack(side="top", fill="x")
        tk.Label(bar, text=tag, font=(FONT, 9, "bold"), fg=tag_fg, bg=BG_HEADER).pack(side="left", padx=8, pady=4)
        title_lbl = tk.Label(bar, text=title, font=(FONT, 10, "bold"), fg=TEXT_MAIN, bg=BG_HEADER)
        title_lbl.pack(side="left", padx=4)
        body = tk.Frame(box, bg=BG_PANEL)
        body.pack(fill="both", expand=True)
        return box, body, bar, title_lbl

    def _build_body(self):
        body = tk.Frame(self, bg=BG_BASE)
        body.pack(side="top", fill="both", expand=True, padx=PAD_X, pady=PAD_Y)
        body.columnconfigure(0, weight=112, uniform="col")
        body.columnconfigure(1, weight=100, uniform="col")
        body.rowconfigure(0, weight=1, uniform="row")    # 原本 3:4，上排加高讓 Q2 K 線圖大一點
        body.rowconfigure(1, weight=1, uniform="row")
        self._body = body
        self.q2_zoomed = False
        self.q1 = self._quadrant(body, "左上 Q1", BLUE_TAG, "在倉部位管理總表", BORDER)
        self.q2 = self._quadrant(body, "右上 Q2", AMBER_LIGHT, "個股 K 線（點 Q1／Q3／Q4 帶入）", "#b9791a")
        self.q3 = self._quadrant(body, "左下 Q3", BLUE, "自選股監控", BORDER)
        self.q4 = self._quadrant(body, "右下 Q4", "#34d399", "市場熱力圖", BORDER)
        self.q1[0].grid(row=0, column=0, sticky="nsew", padx=(0, PAD_X), pady=(0, PAD_Y))
        self.q2[0].grid(row=0, column=1, sticky="nsew", padx=(PAD_X, 0), pady=(0, PAD_Y))
        self.q3[0].grid(row=1, column=0, sticky="nsew", padx=(0, PAD_X), pady=(PAD_Y, 0))
        self.q4[0].grid(row=1, column=1, sticky="nsew", padx=(PAD_X, 0), pady=(PAD_Y, 0))
        self.q2_title_lbl = self.q2[3]
        self._build_q1(self.q1[1])
        self._build_q2(self.q2[1])
        self._build_q2_chart(self.q2[1])
        self._build_q2_toggle(self.q2[2])
        if self.q2_chart_mode:
            self.q2_quote.pack_forget()   # 圖表模式收起報價列與風控表，K 線才有空間
        self._build_q3(self.q3[1])
        self._build_q4(self.q4[1])

    def _tree(self, parent, cols, widths):
        tree = ttk.Treeview(parent, columns=[c[0] for c in cols], show="headings", style="Dark.Treeview")
        for (key, lab), w in zip(cols, widths):
            tree.heading(key, text=lab)
            tree.column(key, width=w, anchor="e" if key not in ("code", "name", "side", "sig") else "w")
        return tree

    def _build_q1(self, parent):
        cols = [("code", "代號"), ("name", "商品"), ("side", "方向"), ("qty", "庫存"),
                ("avg", "均價"), ("live", "現價"), ("tp", "目標"), ("sl", "停損")]
        tree = self._tree(parent, cols, [80, 90, 60, 70, 80, 80, 80, 80])
        tree.pack(fill="both", expand=True, padx=8, pady=8)
        for row in OPEN_10:
            tree.insert("", "end", values=row)
        tree.bind("<<TreeviewSelect>>", self._on_q1_select)
        self.q1_tree = tree
        if REAL_MODE:
            tree.insert("", "end", values=("", "查詢群益帳務中…", "", "", "", "", "", ""))
            self.q1_note = tk.Label(self.q1[2], text="", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_HEADER)
            self.q1_note.pack(side="left", padx=8)
            self._button(self.q1[2], "↻ 重新查詢", self._load_real_positions).pack(side="right", padx=8, pady=4)
            self.after(300, self._load_real_positions)

    def _load_real_positions(self):
        """背景向資料中繼查群益帳務（只查詢），查完填進 Q1。"""
        import threading
        self.q1_note.config(text="查詢中…")

        def work():
            try:
                import real_data
                rows, note = real_data.positions()
            except Exception as exc:  # noqa: BLE001
                rows, note = [], "帳務查詢失敗：%s" % exc
            self.after(0, lambda: self._fill_q1(rows, note))
        threading.Thread(target=work, daemon=True).start()

    def _fill_q1(self, rows, note):
        global OPEN_10
        OPEN_10 = list(rows)
        self.q1_tree.delete(*self.q1_tree.get_children())
        for r in rows:
            self.q1_tree.insert("", "end", values=r)
            self._name_map[r[0]] = r[1]
        if not rows:
            self.q1_tree.insert("", "end", values=("", note[:40], "", "", "", "", "", ""))
        self.q1_note.config(text=note, fg=UP if ("失敗" in note or "尚未" in note) else TEXT_MUTED)

    def _build_q3(self, parent):
        cols = [("no", "#"), ("code", "代號"), ("name", "商品"), ("px", "現價"),
                ("pct", "漲跌%"), ("lo", "低"), ("hi", "高"), ("sig", "訊號")]
        tree = self._tree(parent, cols, [40, 80, 90, 70, 70, 60, 60, 90])
        tree.pack(fill="both", expand=True, padx=8, pady=8)
        for w in WATCH_30:
            tag = "up" if w[4] > 0 else ("down" if w[4] < 0 else "flat")
            tree.insert("", "end", values=(w[0], w[1], w[2], w[3], "%+.2f" % w[4], w[5], w[6], w[9]), tags=(tag,))
        tree.tag_configure("up", foreground=UP)
        tree.tag_configure("down", foreground=DOWN)
        tree.tag_configure("flat", foreground=FLAT)
        tree.bind("<<TreeviewSelect>>", self._on_q3_select)
        self.q3_tree = tree

    def _build_q4(self, parent):
        self.q4_heat = heatmap_q3.HeatmapView(parent, _real_heat_rows(heatmap_q3.sample_rows()), on_pick=self._focus_q2_symbol)
        self.q4_heat.pack(fill="both", expand=True)

    def _build_q2(self, parent):
        wrap = tk.Frame(parent, bg=BG_PANEL)
        wrap.pack(fill="x", padx=10, pady=(8, 0))
        self.q2_quote = wrap
        self._q2_vars = {}
        strip = tk.Frame(wrap, bg=BG_PANEL)
        strip.pack(fill="x")
        params = [("1. 現在即時價", "LIVE", AMBER, ""),
                  ("2. 部位均價", "AVG", BLUE, ""),
                  ("3A. 獲利目標", "TP", UP, ""),
                  ("3B. 停損觸發", "SL", DOWN, "")]
        for i, (label, tag, color, val) in enumerate(params):
            box = tk.Frame(strip, bg=BG_INPUT, highlightbackground=BORDER, highlightthickness=1)
            box.pack(side="left", fill="x", expand=True, padx=(0 if i == 0 else 4, 0))
            top = tk.Frame(box, bg=BG_INPUT)
            top.pack(fill="x", padx=6, pady=(4, 0))
            tk.Label(top, text=label, font=(FONT, 8, "bold"), fg=TEXT_MUTED, bg=BG_INPUT).pack(side="left")
            tk.Label(top, text=tag, font=(FONT, 8, "bold"), fg=color, bg=BG_INPUT).pack(side="right")
            var = tk.StringVar(value=val)
            ent = tk.Entry(box, textvariable=var, font=(MONO, 11, "bold"), fg="#ffffff",
                           bg="#141a29", insertbackground="#ffffff", relief="flat", bd=0)
            ent.pack(fill="x", padx=6, pady=(2, 6))
            if tag != "LIVE":      # 現價由行情帶入；均價／目標／停損自己填，Enter 或離開輸入框就套用
                ent.bind("<Return>", self._on_q2_edit)
                ent.bind("<FocusOut>", self._on_q2_edit)
                ent.bind("<KeyRelease>", lambda e: self._q2_edit_later())
            self._q2_vars[tag] = var
        mid = tk.Frame(wrap, bg=BG_PANEL)
        mid.pack(fill="x", pady=(6, 0))
        self.q2_mid = mid
        cols = [("lv", "風控層級"), ("price", "設定價格"), ("gap", "與現價差距"), ("pnl", "損益"), ("act", "動作")]
        tree = self._tree(mid, cols, [140, 90, 90, 90, 90])
        tree.pack(side="left", fill="x", expand=True)
        tree.tag_configure("tp", foreground=UP)
        tree.tag_configure("live", foreground=AMBER)
        tree.tag_configure("avg", foreground=BLUE)
        tree.tag_configure("sl", foreground=DOWN)
        self._q2_tree = tree
        thermo = tk.Frame(mid, bg=BG_INPUT, highlightbackground=BORDER, highlightthickness=1, width=120)
        thermo.pack(side="right", fill="y", padx=(8, 0))
        tk.Label(thermo, text="垂直價格溫度計", font=(FONT, 8), fg=TEXT_MUTED, bg=BG_INPUT).pack(pady=(4, 0))
        cv = tk.Canvas(thermo, bg=BG_INPUT, highlightthickness=0, width=110, height=90)
        cv.pack(fill="both", expand=True, padx=4, pady=4)
        cv.bind("<Configure>", lambda e, c=cv: self._draw_thermo(c))
        self._thermo_cv = cv

    def _build_q2_toggle(self, bar):
        self.q2_toggle_btn = self._button(bar, "📋 風控表" if self.q2_chart_mode else "📈 圖表", self.toggle_q2_view)
        self.q2_toggle_btn.pack(side="right", padx=(0, 8), pady=4)
        self.q2_zoom_btn = self._button(bar, "⛶ 放大", self.toggle_q2_zoom)
        self.q2_zoom_btn.pack(side="right", padx=(0, 6), pady=4)

    def toggle_q2_zoom(self):
        """Q2 佔滿右半邊（蓋過 Q4 熱力圖）／還原。"""
        self.q2_zoomed = not self.q2_zoomed
        if self.q2_zoomed:
            self.q4[0].grid_remove()
            self.q2[0].grid_configure(rowspan=2, pady=0)
        else:
            self.q2[0].grid_configure(rowspan=1, pady=(0, PAD_Y))
            self.q4[0].grid()
        self.q2_zoom_btn.config(text="↙ 還原" if self.q2_zoomed else "⛶ 放大")

    def _build_q2_chart(self, parent):
        self.q2_chart = tk.Frame(parent, bg=BG_INPUT)
        self.q2_chart.pack(fill="both", expand=True, padx=4, pady=4)
        tb = tk.Frame(self.q2_chart, bg=BG_INPUT)
        tb.pack(side="top", fill="x", padx=4, pady=(4, 2))
        self.q2_sym_lbl = tk.Label(tb, text="2330", font=(FONT, 10, "bold"), fg=TEXT_MAIN, bg=BG_INPUT)
        self.q2_sym_lbl.pack(side="left", padx=(2, 10))
        self.q2_iv_btns = {}
        for key, label in (("day", "日線"), ("week", "週線"), ("min", "分K"), ("dual", "雙週期")):
            b = tk.Button(tb, text=label, font=(FONT, 9, "bold"), relief="flat", bd=0, padx=10, pady=1,
                          cursor="hand2", command=lambda k=key: self.set_q2_interval(k))
            b.pack(side="left", padx=2)
            self.q2_iv_btns[key] = b
        # 雙週期：左右兩格各自選週期（只在按「雙週期」時顯示）
        self.q2_dual_bar = tk.Frame(tb, bg=BG_INPUT)
        names = [lab for _k, lab in q2_chart.DUAL_KINDS]
        cur = q2_chart.get_dual()
        lab_of = dict(q2_chart.DUAL_KINDS)
        self.q2_dual_vars = []
        for side, val in (("左", cur[0]), ("右", cur[1])):
            tk.Label(self.q2_dual_bar, text=side, font=(FONT, 9), fg=TEXT_MUTED, bg=BG_INPUT).pack(side="left", padx=(6, 2))
            var = tk.StringVar(value=lab_of.get(val, "日線"))
            cb = ttk.Combobox(self.q2_dual_bar, textvariable=var, values=names, state="readonly", width=6,
                              font=(FONT, 9))
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", self._on_q2_dual_pick)
            self.q2_dual_vars.append(var)
        self.q2_chart_msg = tk.Label(tb, text="", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_INPUT)
        self.q2_chart_msg.pack(side="right")
        self.q2_web_host = tk.Frame(self.q2_chart, bg=BG_INPUT)
        self.q2_web_host.pack(side="top", fill="both", expand=True)
        self._refresh_q2_iv_buttons()

    def _ensure_q2_web(self):
        if self.q2_web is not None:
            return True
        try:
            from tkwebview2.tkwebview2 import WebView2
            self.update_idletasks()
            w = max(300, self.q2_web_host.winfo_width() or 300)
            h = max(200, self.q2_web_host.winfo_height() or 200)
            self.q2_web = WebView2(self.q2_web_host, w, h)
            self.q2_web.pack(fill="both", expand=True)
            q2_chart.bind_webview_loaded(self.q2_web, self._q2_on_webview_loaded)
            return True
        except Exception as exc:
            self._q2_web_error = str(exc)
            self.q2_chart_msg.config(text="圖表無法載入（需 WebView2）：%s" % exc, fg=UP)
            return False

    def _q2_on_webview_loaded(self, *_a):
        self._q2_html_ready = True

    def _refresh_q2_iv_buttons(self):
        cur = keep_q2_interval(self.q2_interval.get())
        for k, b in self.q2_iv_btns.items():
            on = k == cur
            b.config(bg="#26324d" if on else "#1a2234", fg="#ffffff" if on else TEXT_MUTED)
        bar = getattr(self, "q2_dual_bar", None)
        if bar is not None:
            if cur == "dual":
                bar.pack(side="left", padx=(8, 0), after=self.q2_iv_btns["dual"])
            else:
                bar.pack_forget()

    def _on_q2_dual_pick(self, _e=None):
        key_of = {lab: k for k, lab in q2_chart.DUAL_KINDS}
        left, right = (key_of.get(v.get(), "day") for v in self.q2_dual_vars)
        q2_chart.set_dual(left, right)
        if self._q2_html_ready and self.q2_web is not None and self._q2_page_sym == (self.q2_focus_sym or "2330"):
            q2_chart.eval_webview_js(self.q2_web, q2_chart.set_dual_js(left, right))
            self._q2_msg_counts(self.q2_chart_fetch.cached(self.q2_focus_sym or "2330"), "dual")
        else:
            self._paint_q2_chart()

    def toggle_q2_view(self):
        self.q2_chart_mode = not self.q2_chart_mode
        # 圖表與風控表二選一（同時放在螢幕高度不夠時，K 線會被擠到看不見）
        if self.q2_chart_mode:
            self.q2_quote.pack_forget()
            self.q2_chart.pack(fill="both", expand=True, padx=4, pady=4)
            self._paint_q2_chart()
        else:
            self.q2_chart.pack_forget()
            self.q2_quote.pack(fill="x", padx=10, pady=(8, 0))
            self.after(50, lambda: self._draw_thermo(self._thermo_cv))
        self.q2_toggle_btn.config(text="📋 風控表" if self.q2_chart_mode else "📈 圖表")
        self._refresh_q2_title()

    def set_q2_interval(self, key, refresh=True):
        self._q2_keep_kind = keep_q2_interval(key)
        self.q2_interval.set(self._q2_keep_kind)
        self._refresh_q2_iv_buttons()
        if not refresh:
            return
        if self._q2_html_ready and self.q2_web is not None and self._q2_page_sym == (self.q2_focus_sym or "2330"):
            q2_chart.eval_webview_js(self.q2_web, q2_chart.set_kind_js(self._q2_keep_kind))
            self.q2_chart_msg.config(
                text="TradingView 元件內切換 %s（不重產假資料）" % self._q2_keep_kind)
            return
        self._paint_q2_chart()

    def _on_q1_select(self, _e=None):
        sel = self.q1_tree.selection()
        if not sel:
            return
        self._focus_q2_symbol(str(self.q1_tree.item(sel[0], "values")[0]))

    def _on_q3_select(self, _e=None):
        sel = self.q3_tree.selection()
        if not sel:
            return
        self._focus_q2_symbol(str(self.q3_tree.item(sel[0], "values")[1]))

    def _focus_q2_symbol(self, raw):
        parts = str(raw or "").strip().split()
        sym = parts[0] if parts else None
        if not sym:
            return
        keep = keep_q2_interval(self._q2_keep_kind or self.q2_interval.get())
        self.q2_focus_sym = sym
        self._q2_keep_kind = keep
        self.q2_interval.set(keep)
        self._load_q2_levels(sym)
        self._set_q2_sym_label(sym)
        self._refresh_q2_title()
        self._refresh_q2_iv_buttons()
        self._paint_q2_chart()
        self._draw_thermo(self._thermo_cv)

    def _set_q2_sym_label(self, sym):
        nm = self._name_map.get(sym, "")
        self.q2_sym_lbl.config(text=("%s %s" % (sym, nm)).strip())

    def _refresh_q2_title(self):
        label = self.q2_sym_lbl.cget("text") if getattr(self, "q2_sym_lbl", None) else (self.q2_focus_sym or "")
        if self.q2_chart_mode:
            self.q2_title_lbl.config(text="%s — TradingView K 線" % label)
        else:
            self.q2_title_lbl.config(text="%s — 即時股價／風控" % label)

    def _load_q2_levels(self, sym):
        row = match_open_row(sym)
        pack = self.q2_chart_fetch.cached(sym)
        if pack is None:
            self.q2_chart_fetch.submit(sym)
            pack = self.q2_chart_fetch.cached(sym)
        px = q2_chart.last_close(pack) if pack else None
        if row:
            _s, name, side, qty, avg, sample, tp, sl = row

            def _f(v):   # 群益庫存沒有目標／停損（空字串）→ 0，不要讓點選當掉
                try:
                    return float(v)
                except (TypeError, ValueError):
                    return 0.0
            if px is None:
                px = sample
            self._q2_levels = {"name": name, "side": side, "qty": qty,
                               "avg": _f(avg), "tp": _f(tp), "sl": _f(sl), "px": _f(px)}
        else:
            self._q2_levels = {"name": self._name_map.get(sym, sym), "side": "", "qty": 0,
                               "avg": float(px or 0), "tp": 0, "sl": 0, "px": float(px or 0)}
        self._apply_saved_levels(sym)
        self._render_q2_levels()

    # ---- 風控表：使用者自己填的均價／目標／停損，依代號存檔（只存數字，沒有帳密）
    def _levels_path(self):
        return os.path.join(HERE, "..", "真實資料", "risk_levels.json")

    def _saved_levels(self):
        import json
        try:
            with open(self._levels_path(), encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def _apply_saved_levels(self, sym):
        sv = self._saved_levels().get(sym)
        if sv:
            for k in ("avg", "tp", "sl"):
                if sv.get(k):
                    self._q2_levels[k] = float(sv[k])

    def _save_levels(self):
        import json
        sym = self.q2_focus_sym
        lv = self._q2_levels or {}
        data = self._saved_levels()
        data[sym] = {k: lv.get(k) or 0 for k in ("avg", "tp", "sl")}
        try:
            with open(self._levels_path(), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _q2_edit_later(self):
        if getattr(self, "_q2_edit_job", None):
            self.after_cancel(self._q2_edit_job)
        self._q2_edit_job = self.after(600, self._on_q2_edit)

    def _on_q2_edit(self, _e=None):
        if getattr(self, "_q2_rendering", False):
            return
        lv = self._q2_levels
        if lv is None:
            return

        def num(tag):
            try:
                return float(str(self._q2_vars[tag].get()).replace(",", "").strip() or 0)
            except ValueError:
                return None
        vals = {k: num(t) for k, t in (("avg", "AVG"), ("tp", "TP"), ("sl", "SL"))}
        if any(v is None for v in vals.values()):
            self.q2_chart_msg.config(text="風控表：價格要填數字", fg=UP)
            return
        if all(abs(vals[k] - (lv.get(k) or 0)) < 1e-9 for k in vals):
            return
        lv.update(vals)
        self._save_levels()
        self._render_q2_levels(keep_entries=True)
        self.q2_chart_msg.config(text="風控表已更新並記住（%s）" % self.q2_focus_sym, fg=TEXT_MUTED)

    def _render_q2_levels(self, keep_entries=False):
        lv = self._q2_levels
        self._q2_rendering = True
        try:
            if not keep_entries:
                self._q2_vars["LIVE"].set("%.2f" % lv["px"] if lv["px"] else "")
                self._q2_vars["AVG"].set("%.2f" % lv["avg"] if lv["avg"] else "")
                self._q2_vars["TP"].set("%.2f" % lv["tp"] if lv["tp"] else "")
                self._q2_vars["SL"].set("%.2f" % lv["sl"] if lv["sl"] else "")
        finally:
            self._q2_rendering = False
        self._q2_tree.delete(*self._q2_tree.get_children())
        px = lv["px"] or 0
        avg = lv["avg"] or 0
        sign = -1 if str(lv.get("side", "")).upper().startswith(("SHORT", "S")) else 1

        def pnl_text(price):          # 該價位成交時相對均價的損益%
            return "%+.2f%%" % ((price - avg) / avg * 100 * sign) if price and avg else ""
        hit_tp = bool(px and lv["tp"] and ((px >= lv["tp"]) if sign > 0 else (px <= lv["tp"])))
        hit_sl = bool(px and lv["sl"] and ((px <= lv["sl"]) if sign > 0 else (px >= lv["sl"])))
        rows = [
            ("▲ 獲利目標 (TP)", lv["tp"], pnl_text(lv["tp"]), "已達標" if hit_tp else "", "tp"),
            ("● 現在即時價 (LIVE)", px, pnl_text(px), "", "live"),
            ("◆ 部位均價 (AVG)", avg, "", "", "avg"),
            ("▼ 停損防線 (SL)", lv["sl"], pnl_text(lv["sl"]), "已觸價" if hit_sl else "", "sl"),
        ]
        for lab, price, pnl, act, tag in rows:
            gap = (price - px) if price and px else 0
            self._q2_tree.insert("", "end", values=(lab, "%.2f" % price if price else "--",
                                                    "%+.2f" % gap, pnl, act), tags=(tag,))
        self._draw_thermo(self._thermo_cv)

    def _draw_thermo(self, cv):
        cv.delete("all")
        lv = self._q2_levels or {}
        marks = [(lv.get(k) or 0, lab, col) for k, lab, col in
                 (("tp", "TP", UP), ("px", "現", AMBER), ("avg", "均", BLUE), ("sl", "SL", DOWN))]
        marks = [m for m in marks if m[0]]
        h = max(cv.winfo_height(), 40)
        w = max(cv.winfo_width(), 40)
        cv.create_rectangle(w / 2 - 6, 8, w / 2 + 6, h - 8, fill="#1a2234", outline=BORDER)
        if not marks:
            return
        lo, hi = min(m[0] for m in marks), max(m[0] for m in marks)
        span = max(hi - lo, 1e-6)

        def y(v):
            return 14 + (hi - v) / span * (h - 28)
        for price, lab, col in marks:
            yy = y(price)
            cv.create_line(w / 2 - 14, yy, w / 2 + 14, yy, fill=col, width=2)
            cv.create_text(w / 2 - 16, yy, text=lab, anchor="e", fill=col, font=(FONT, 8, "bold"))
            cv.create_text(w / 2 + 16, yy, text="%.2f" % price, anchor="w", fill=col, font=(MONO, 8))

    def _paint_q2_chart(self, pack=None):
        if not getattr(self, "q2_web_host", None):
            return
        token = q2_chart.next_paint_token(self)
        sym = self.q2_focus_sym or "2330"
        key = keep_q2_interval(self._q2_keep_kind or self.q2_interval.get())
        if pack is None:
            self.q2_chart_fetch.submit(sym)
            pack = self.q2_chart_fetch.cached(sym)
        if pack is None and self.q2_chart_fetch.loading(sym):
            self.q2_chart_msg.config(text="讀取 %s K 線中…（群益／雪鴞回補，約 5～30 秒）" % sym)
            self.after(700, lambda s=sym: self.q2_focus_sym == s and self._paint_q2_chart())
            return
        if not q2_chart.paint_token_ok(self, token):
            return
        html = q2_chart.build_html(pack, key, sym)
        self._q2_last_html = html
        if not self._ensure_q2_web():
            self.q2_chart_msg.config(text="TradingView HTML 已就緒（WebView2 未載入）")
            return
        if self._q2_html_ready and self._q2_page_sym == sym:
            q2_chart.eval_webview_js(self.q2_web, q2_chart.load_pack_js(pack, key, sym))
        else:
            self._q2_html_ready = False
            q2_chart.push_html(self.q2_web, html)
            self._q2_page_sym = sym
        self._q2_msg_counts(pack, key)

    def _q2_msg_counts(self, pack, key):
        if not pack:
            return
        lab_of = dict(q2_chart.DUAL_KINDS)
        if key == "dual":
            l, r = q2_chart.get_dual()
            desc = "雙週期　左 %s %d 根｜右 %s %d 根" % (
                lab_of[l], len(q2_chart.bars_for_kind(pack, l)), lab_of[r], len(q2_chart.bars_for_kind(pack, r)))
        else:
            desc = "%s　%d 根" % (key, len(q2_chart.bars_for_kind(pack, key)))
        if pack.get("real"):
            mins = "" if pack.get("min") else "（分K 已向群益中樞請求，稍後重點一次）"
            self.q2_chart_msg.config(text="真實資料 %s（週K／月K由日K合成）%s" % (desc, mins), fg=TEXT_MUTED)
        else:
            self.q2_chart_msg.config(text="TradingView mock %s（週K由日K合成）" % desc, fg=TEXT_MUTED)

    def _poll_focus_bus(self):
        if focus_bus is not None:
            got = focus_bus.read_latest(self._focus_ts)
            if got:
                sym, ts = got
                self._focus_ts = ts
                if sym:
                    self._focus_q2_symbol(sym)
        self.after(500, self._poll_focus_bus)

    def _open_risk(self):
        if not os.path.isfile(RISK_PATH):
            return
        py = sys.executable
        subprocess.Popen([py, "-B", "-X", "utf8", RISK_PATH], cwd=HERE)


WarRoomApp = WarroomApp


def _sandbox_demo():
    app = WarroomApp()
    app.withdraw()
    app.update()
    try:
        assert app.q1_tree.get_children()
        assert app.q3_tree.get_children()
        pack = app.q2_chart_fetch.cached("2330")
        html = getattr(app, "_q2_last_html", None) or q2_chart.build_html(pack, "day", "2330")
        assert q2_chart.uses_tradingview_component(html)
        assert q2_chart.interval_switch_is_in_component(html)
        assert "api_key" not in html.lower()
        day_n = len(q2_chart.bars_for_kind(pack, "day"))
        app.set_q2_interval("week")
        app.update()
        week_n = len(q2_chart.bars_for_kind(pack, "week"))
        assert week_n < day_n
        assert "__q2SetKind" in q2_chart.set_kind_js("week")
        q1_kids = app.q1_tree.get_children()
        app.q1_tree.selection_set(q1_kids[4])
        app._on_q1_select()
        app.update()
        assert app.q2_focus_sym == "NVDA.CFD"
        assert keep_q2_interval(app._q2_keep_kind) == "week"
        q3_kids = app.q3_tree.get_children()
        app.q3_tree.selection_set(q3_kids[2])
        app._on_q3_select()
        app.update()
        assert app.q2_focus_sym == "2454"
        assert "2454" in app.q2_sym_lbl.cget("text")
        assert keep_q2_interval(app._q2_keep_kind) == "week"
        assert callable(app._open_risk)
        assert "draw_canvas" not in (getattr(app, "_q2_last_html", "") or "")
        print("OK（戰情室沙盒：TradingView 嵌入、元件內日週切換、Q1/Q3 聯動、週K合成 %d<%d）" % (week_n, day_n))
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        pack = q2_chart.mock_pack("2330")
        assert len(pack["week"]) < len(pack["day"])
        print("warroom_layout selftest OK")
    elif "--sandbox-demo" in sys.argv:
        _sandbox_demo()
    else:
        WarroomApp().mainloop()
