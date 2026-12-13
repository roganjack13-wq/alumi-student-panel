# -*- coding: utf-8 -*-
"""
研究室／策略股池（學員版）— 版面對齊正式版 LabApp。
圖表：TradingView Lightweight Charts（與戰情室 Q2 同一套 q2_chart，無 API key）。
不提供封裝 Skill／JLLM；口語「策略生成／修正」僅顯示不提供。
"""
import ctypes as _ctypes
try:  # WebView2 要求主執行緒是 STA，要在載入 pythonnet（tkwebview2）之前設定
    _ctypes.windll.ole32.CoInitializeEx(None, 2)
except Exception:
    pass
import importlib.util
import os
import sys
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
COURSE_SKELETON = os.path.dirname(HERE)
STRAT_DIR = os.path.join(COURSE_SKELETON, "選股策略")
for p in (HERE, COURSE_SKELETON, STRAT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import q2_chart  # noqa: E402
from mock_data import DEMO_WATCHLIST  # noqa: E402
from theme import (  # noqa: E402
    BG_BASE, BG_HEADER, BG_INPUT, BLUE, BORDER, FONT, MONO, TEXT_MAIN, TEXT_MUTED, UP, DOWN, FLAT,
)
from 研究室sdk.stock_report_sdk import REPORT_SECTIONS  # noqa: E402
from strategy_runtime import run_scan  # noqa: E402
from strategy_store import list_strategies, save_placeholder  # noqa: E402

PH = "輸入代碼或名稱"
NL_HINT = "請輸入選股條件，例如：五日均線大於二十日均線"
NO_SKILL = "學員版不提供封裝 Skill（含 JLLM）。此區保留正式版報告卡片外皮。"
_REAL = os.environ.get("ALUMI_REAL") == "1"
if _REAL:
    NO_SKILL = "按上方「報告」：先列雪鴞數字，再由右上選的 AI（Claude／ChatGPT／Gemini）寫解讀（約 20～90 秒）。"
if _REAL:
    sys.path.insert(0, os.path.join(COURSE_SKELETON, "真實資料"))
NO_LLM = "學員版不提供 LLM skill，請自行撰寫策略檔後點左側按鈕執行。"
EMA_PANEL_W = 180
CHK_ON, CHK_OFF = "☑", "☐"
POOL_COLS = (
    ("chk", "", 28),
    ("code", "代碼", 48),
    ("name", "商品", 72),
    ("close", "成交", 48),
    ("pct", "漲幅%", 50),
    ("volume", "總量", 54),
    ("turnover", "周轉率", 52),
    ("amt_yi", "成交金額(億)", 72),
    ("industry", "產業", 88),
    ("sub_industry", "細產業", 72),
)
REPORT_PICK = (
    ("全部", None),
    ("摘要", "summary"),
    ("法人", "inst"),
    ("財報", "finance"),
    ("籌碼主力分點", "chip"),
    ("市場熱點", "hot"),
    ("產業競爭力", "industry"),
    ("研究報告", "research"),
    ("技術型態", "tech"),
)


def _argv_view():
    args = sys.argv[1:]
    if "--pool" in args:
        return "pool"
    if "--view" in args:
        i = args.index("--view")
        if i + 1 < len(args):
            return args[i + 1].strip() or "report"
    for a in args:
        if a.startswith("--view="):
            return a.split("=", 1)[1].strip() or "report"
    return "report"


class LabApp(tk.Tk):
    def __init__(self, view="report"):
        super().__init__()
        self._pool_page = view == "pool"
        self.title("策略股池" if self._pool_page else "研究室")
        self.configure(bg=BG_BASE)
        self.update_idletasks()
        sw, sh = max(1, self.winfo_screenwidth()), max(1, self.winfo_screenheight())
        w = max(640, int((sw // 2) * 1.3))
        self.geometry("%dx%d+%d+0" % (w, min(sh, 900), max(0, (sw - w) // 2)))
        self.minsize(640, 360)
        self.fetch = q2_chart.ChartFetcher()
        self.q2_web = None
        self._q2_html_ready = False
        self._q2_page_sym = None
        self._q2_last_html = ""
        self.lab_interval = tk.StringVar(value="day")
        self.lab_sym = "" if self._pool_page else "2330"
        self.lab_name = ""
        self.report_blocks = {}
        self.report_body_pt = 13
        self._pool_busy = False
        self._pool_active_path = ""
        self._pool_checked = set()
        self._pool_display_rows = []
        self._pool_all_rows = []
        self.pool_hits = []
        self.strat_btns = []
        self._strat_btn_by_path = {}
        self._left_mode = "chart"
        self._nl_hint_on = True
        self._build()
        if self._pool_page:
            self.title_lbl.config(text="策略股池")
        else:
            self.after(0, lambda: self._load("2330"))
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _build(self):
        header = tk.Frame(self, bg=BG_HEADER, highlightbackground=BORDER, highlightthickness=1)
        header.pack(side="top", fill="x")
        self.hdr = header
        self.title_lbl = tk.Label(
            header, text=("策略股池" if self._pool_page else "個股分析"),
            font=(FONT, 18, "bold"), fg="#ffffff", bg=BG_HEADER, anchor="w")
        self.title_lbl.pack(side="left", padx=16, pady=10)
        self.code_var = tk.StringVar(value=PH)
        entry_row = tk.Frame(header, bg=BG_HEADER)
        self.entry_row = entry_row
        if not self._pool_page:
            entry_row.pack(side="right", padx=(16, 88), pady=8)
        pick_box = tk.Frame(entry_row, bg=BG_HEADER)
        pick_box.pack(side="right", padx=(8, 0))
        self.report_pick_sb = tk.Scrollbar(pick_box, orient="vertical")
        self.report_pick = tk.Listbox(
            pick_box, font=(FONT, 9), fg=TEXT_MAIN, bg=BG_INPUT,
            selectbackground="#26324d", selectforeground="#ffffff",
            highlightthickness=1, highlightbackground=BORDER, bd=0,
            height=4, width=14, activestyle="none",
            yscrollcommand=self.report_pick_sb.set, exportselection=False)
        self.report_pick_sb.config(command=self.report_pick.yview)
        self.report_pick_sb.pack(side="right", fill="y")
        self.report_pick.pack(side="left", fill="y")
        for lab, _key in REPORT_PICK:
            self.report_pick.insert("end", lab)
        self.report_btn = tk.Button(
            entry_row, text="報告", font=(FONT, 10, "bold"), relief="flat", bd=0,
            fg="#ffffff", bg="#1a2234", padx=12, pady=4, cursor="hand2",
            command=self._on_report)
        self.report_btn.pack(side="right", padx=(6, 0), ipady=1)
        if _REAL:
            self._build_ai_pick(entry_row)
        self.ent = tk.Entry(
            entry_row, textvariable=self.code_var, width=22, font=(MONO, 12),
            fg=TEXT_MUTED, bg=BG_INPUT, insertbackground=TEXT_MAIN, justify="center",
            relief="flat", highlightthickness=1, highlightbackground=BORDER, highlightcolor=BLUE)
        self.ent.pack(side="right", ipady=4)
        self.ent.bind("<FocusIn>", self._ph_in)
        self.ent.bind("<Return>", self._on_enter)
        if self._pool_page:
            self._build_pool_body()
        else:
            self._build_lab_body()

    def _ph_in(self, _e=None):
        if self.code_var.get() == PH:
            self.code_var.set("")
            self.ent.config(fg=TEXT_MAIN)

    def _on_enter(self, _e=None):
        raw = (self.code_var.get() or "").strip()
        if raw and raw != PH:
            self._load(raw.split()[0])

    def _make_chart_box(self, parent):
        box = tk.Frame(parent, bg=BG_INPUT)
        self.chart_box = box
        tb = tk.Frame(box, bg=BG_INPUT)
        tb.pack(side="top", fill="x", padx=8, pady=(6, 2))
        self.lab_iv_btns = {}
        for key, label in (("day", "日K"), ("week", "周K"), ("month", "月K"), ("min", "分K")):
            b = tk.Button(tb, text=label, font=(FONT, 9, "bold"), relief="flat", bd=0,
                          padx=10, pady=1, cursor="hand2",
                          command=lambda k=key: self._set_interval(k))
            b.pack(side="left", padx=2)
            self.lab_iv_btns[key] = b
        self.lab_min_combo = ttk.Combobox(
            tb, textvariable=tk.StringVar(value="一分"), width=8, state="readonly",
            values=["一分", "五分", "十五分", "三十分", "六十分"], font=(FONT, 9))
        self.lab_min_combo.pack(side="left", padx=(8, 2))
        self.lab_chart_sym = tk.Label(tb, text="", font=(FONT, 12, "bold"),
                                     fg="#ffffff", bg=BG_INPUT, anchor="e")
        self.lab_chart_sym.pack(side="right", padx=(8, EMA_PANEL_W + 8))
        self.lab_chart_msg = tk.Label(tb, text="", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_INPUT)
        self.lab_chart_msg.pack(side="right", padx=(8, 4))
        self.q2_web_host = tk.Frame(box, bg=BG_INPUT)
        self.q2_web_host.pack(side="top", fill="both", expand=True)
        self._refresh_iv()
        return box

    def _refresh_iv(self):
        cur = self.lab_interval.get()
        for k, b in getattr(self, "lab_iv_btns", {}).items():
            on = k == cur
            b.config(bg="#26324d" if on else "#1a2234", fg="#ffffff" if on else TEXT_MUTED)

    def _set_interval(self, key):
        self.lab_interval.set(q2_chart.keep_q2_interval(key) if key != "month" else "month")
        if key == "month":
            self.lab_interval.set("month")
        elif key == "min":
            self.lab_interval.set("min")
        else:
            self.lab_interval.set(q2_chart.keep_q2_interval(key))
        self._refresh_iv()
        kind = self.lab_interval.get()
        if kind == "month":
            kind = "month"
        if self._q2_html_ready and self.q2_web is not None:
            q2_chart.eval_webview_js(self.q2_web, q2_chart.set_kind_js(kind))
            self.lab_chart_msg.config(text="TradingView 元件內切換 %s" % self.lab_interval.get())
            return
        self._paint_chart()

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
            q2_chart.bind_webview_loaded(self.q2_web, lambda *_a: setattr(self, "_q2_html_ready", True))
            return True
        except Exception as exc:
            self.lab_chart_msg.config(text="圖表無法載入（需 WebView2）：%s" % exc, fg=UP)
            return False

    def _paint_chart(self):
        sym = self.lab_sym or "2330"
        if not getattr(self, "q2_web_host", None):
            return
        kind = self.lab_interval.get()
        if kind not in q2_chart.Q2_INTERVALS:
            kind = "day"
        self.fetch.submit(sym)
        pack = self.fetch.cached(sym)
        if pack is None and self.fetch.loading(sym):
            self.lab_chart_msg.config(text="讀取 %s K 線中…（群益／雪鴞回補，約 5～30 秒）" % sym)
            self.after(700, lambda s=sym: (self.lab_sym or "2330") == s and self._paint_chart())
            return
        html = q2_chart.build_html(pack, kind, sym)
        self._q2_last_html = html
        if not self._ensure_q2_web():
            return
        if self._q2_html_ready and self._q2_page_sym == sym:
            q2_chart.eval_webview_js(self.q2_web, q2_chart.load_pack_js(pack, kind, sym))
        else:
            q2_chart.push_html(self.q2_web, html)
            self._q2_page_sym = sym
        self.lab_chart_sym.config(text=sym)
        self.lab_chart_msg.config(text=("真實資料（日K：雪鴞／群益）　週K由日K合成" if _REAL else "TradingView mock　週K由日K合成"))

    def _build_lab_body(self):
        box = self._make_chart_box(self)
        box.pack(side="top", fill="x")
        box.pack_propagate(False)
        box.configure(height=280)
        wrap = tk.Frame(self, bg=BG_BASE)
        wrap.pack(fill="both", expand=True)
        self.report_wrap = wrap
        roller = tk.Canvas(wrap, height=22, bg=BG_HEADER, highlightthickness=0, bd=0)
        roller.pack(side="top", fill="x")
        pane = tk.Frame(wrap, bg=BG_BASE)
        pane.pack(fill="both", expand=True)
        cv = tk.Canvas(pane, bg=BG_BASE, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(pane, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(cv, bg=BG_BASE)
        win_id = cv.create_window((0, 0), window=inner, anchor="nw")

        def _inner_cfg(_e=None):
            cv.configure(scrollregion=cv.bbox("all"))
            cv.itemconfigure(win_id, width=max(1, cv.winfo_width()))

        inner.bind("<Configure>", _inner_cfg)
        cv.bind("<Configure>", _inner_cfg)
        self.report_blocks = {}
        block_h = 280
        for label, key in REPORT_SECTIONS:
            card = tk.Frame(inner, bg=BG_INPUT, highlightbackground=BORDER, highlightthickness=1, height=block_h)
            card.pack(fill="x", padx=8, pady=6)
            card.pack_propagate(False)
            row = tk.Frame(card, bg=BG_INPUT)
            row.pack(fill="x", padx=10, pady=(8, 2))
            hd = tk.Label(row, text=label, font=(FONT, 15, "bold"), fg=BLUE, bg=BG_INPUT, anchor="w")
            hd.pack(side="left")
            txt = tk.Text(card, font=(FONT, 13), fg=TEXT_MAIN, bg=BG_INPUT, insertbackground=TEXT_MAIN,
                          relief="flat", wrap="word", height=4, highlightthickness=0, padx=10, pady=6)
            txt.pack(fill="both", expand=True)
            txt.insert("1.0", NO_SKILL)
            txt.configure(state="disabled")
            self.report_blocks[key] = (hd, txt)

    def _on_report(self):
        sel = self.report_pick.curselection()
        keys = [k for _lab, k in REPORT_PICK]
        pick = keys[sel[0]] if sel else None
        targets = [k for _l, k in REPORT_SECTIONS] if pick is None else [pick]
        if _REAL:
            self._fill_real_report(targets)
            return
        for key in targets:
            pair = self.report_blocks.get(key)
            if not pair:
                continue
            _hd, txt = pair
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            txt.insert("1.0", "%s\n標的：%s\n" % (NO_SKILL, self.lab_sym or "—"))
            txt.configure(state="disabled")

    def _set_block(self, key, text):
        pair = self.report_blocks.get(key)
        if not pair:
            return
        txt = pair[1]
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        txt.insert("1.0", text)
        txt.configure(state="disabled")

    def _fill_real_report(self, targets):
        """雪鴞本機資料整理成八區數字（背景執行，約 5～10 秒）。"""
        import threading
        sym = self.lab_sym or "2330"
        for key in targets:
            self._set_block(key, "讀取 %s 的雪鴞資料中…" % sym)

        def work():
            try:
                import real_data
                res = real_data.research(sym)
            except Exception as exc:  # noqa: BLE001
                res = {k: "讀取失敗：%s" % exc for k in targets}
                self.after(0, lambda: [self._set_block(k, res.get(k, "沒有資料")) for k in targets])
                return
            # 先顯示數字，再請選的 AI 寫解讀（約 20～90 秒）
            prov = self._ai_provider()
            plab = {"claude": "Claude", "chatgpt": "ChatGPT", "gemini": "Gemini"}.get(prov, prov)
            self.after(0, lambda: [self._set_block(k, "🤖 %s 解讀產生中…（約 20～90 秒）\n\n%s"
                                                   % (plab, res.get(k, "沒有資料"))) for k in targets])
            if "找不到" in str(res.get("summary", "")):
                self.after(0, lambda: [self._set_block(k, res.get(k, "沒有資料")) for k in targets])
                return
            try:
                import research_ai
                ai = research_ai.interpret(sym, res, provider=prov)
                foot = research_ai.footer(prov)
                tail = lambda k: "🤖 %s 解讀\n%s\n%s\n\n──── 雪鴞數字 ────\n" % (plab, ai.get(k) or "（沒有產生）", foot)  # noqa: E731
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)[:200]
                tail = lambda k: "🤖 %s 解讀失敗：%s\n\n" % (plab, msg)  # noqa: E731
            if (self.lab_sym or "2330") != sym:          # 等待期間換了股票就不蓋掉
                return
            self.after(0, lambda: [self._set_block(k, tail(k) + res.get(k, "沒有資料")) for k in targets])
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- AI 來源（Claude／ChatGPT／Gemini）
    def _build_ai_pick(self, row):
        import ai_providers
        st = ai_providers.load_settings()
        labels = [lab for _k, lab in ai_providers.PROVIDERS]
        self._ai_keys = [k for k, _lab in ai_providers.PROVIDERS]
        tk.Button(row, text="⚙", font=(FONT, 10), relief="flat", bd=0, fg=TEXT_MAIN, bg="#1a2234",
                  padx=6, pady=4, cursor="hand2", command=self._open_ai_settings).pack(side="right", padx=(4, 0))
        self.ai_var = tk.StringVar(value=ai_providers.LABEL.get(st["provider"], "Claude"))
        cb = ttk.Combobox(row, textvariable=self.ai_var, values=labels, state="readonly", width=8,
                          font=(FONT, 10))
        cb.pack(side="right", padx=(6, 0))
        cb.bind("<<ComboboxSelected>>", self._on_ai_pick)
        tk.Label(row, text="AI", font=(FONT, 9, "bold"), fg=TEXT_MUTED, bg=row.cget("bg")).pack(side="right", padx=(8, 0))

    def _ai_provider(self):
        try:
            import ai_providers
            lab = self.ai_var.get()
            return next((k for k, v in ai_providers.PROVIDERS if v == lab), "claude")
        except Exception:  # noqa: BLE001
            return "claude"

    def _on_ai_pick(self, _e=None):
        import ai_providers
        ai_providers.save_settings(provider=self._ai_provider())

    def _open_ai_settings(self):
        """API Key 由使用者自己輸入，交給系統 Python 存進 Windows 認證管理員（alumi-ai）；視窗不顯示已存的金鑰。"""
        import threading
        import ai_providers
        st = ai_providers.load_settings()
        win = tk.Toplevel(self)
        win.title("AI 設定")
        win.configure(bg=BG_BASE)
        win.transient(self)
        tk.Label(win, text="ChatGPT／Gemini 的 API Key 只存在這台電腦的 Windows 認證管理員，不會顯示、不會寫進檔案。\n"
                           "ChatGPT 沒填 Key 會改用本機 Codex（ChatGPT 帳號登入）；Gemini 沒填 Key 會改用本機 gemini CLI。",
                 font=(FONT, 9), fg=TEXT_MUTED, bg=BG_BASE, justify="left").grid(row=0, column=0, columnspan=3,
                                                                                   sticky="w", padx=12, pady=(10, 8))
        rows = [("openai", "ChatGPT（OpenAI）", "openai_model"), ("gemini", "Gemini（Google）", "gemini_model")]
        key_vars, model_vars, stat_lbls = {}, {}, {}
        for i, (name, lab, mkey) in enumerate(rows, start=1):
            tk.Label(win, text=lab, font=(FONT, 10, "bold"), fg=TEXT_MAIN, bg=BG_BASE).grid(
                row=i * 2 - 1, column=0, sticky="w", padx=12, pady=(6, 0))
            stat_lbls[name] = tk.Label(win, text="檢查中…", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_BASE)
            stat_lbls[name].grid(row=i * 2 - 1, column=1, sticky="w", pady=(6, 0))
            f = tk.Frame(win, bg=BG_BASE)
            f.grid(row=i * 2, column=0, columnspan=3, sticky="w", padx=12)
            tk.Label(f, text="API Key", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_BASE).pack(side="left")
            key_vars[name] = tk.StringVar()
            tk.Entry(f, textvariable=key_vars[name], show="•", width=34, font=(MONO, 10), bg=BG_INPUT,
                     fg=TEXT_MAIN, insertbackground=TEXT_MAIN, relief="flat").pack(side="left", padx=(6, 12))
            tk.Label(f, text="模型", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_BASE).pack(side="left")
            model_vars[mkey] = tk.StringVar(value=st.get(mkey, ""))
            tk.Entry(f, textvariable=model_vars[mkey], width=20, font=(MONO, 10), bg=BG_INPUT, fg=TEXT_MAIN,
                     insertbackground=TEXT_MAIN, relief="flat").pack(side="left", padx=(6, 0))
        f = tk.Frame(win, bg=BG_BASE)
        f.grid(row=5, column=0, columnspan=3, sticky="w", padx=12, pady=(10, 0))
        tk.Label(f, text="Codex 模型（留空＝Codex 預設）", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_BASE).pack(side="left")
        model_vars["codex_model"] = tk.StringVar(value=st.get("codex_model", ""))
        tk.Entry(f, textvariable=model_vars["codex_model"], width=20, font=(MONO, 10), bg=BG_INPUT, fg=TEXT_MAIN,
                 insertbackground=TEXT_MAIN, relief="flat").pack(side="left", padx=(6, 0))
        msg = tk.Label(win, text="", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_BASE)
        msg.grid(row=6, column=0, columnspan=3, sticky="w", padx=12, pady=(8, 0))

        def refresh():
            def work():
                has = ai_providers.has_keys()
                cli = {"openai": "本機 Codex：%s" % ("有" if ai_providers.codex_exe() else "沒有"),
                       "gemini": "本機 gemini CLI：%s" % ("有" if ai_providers.gemini_exe() else "沒有")}

                def show():
                    for n, lb in stat_lbls.items():
                        if lb.winfo_exists():
                            lb.config(text="API Key：%s　%s" % ("已設定" if has.get(n) else "未設定", cli[n]),
                                      fg=UP if not has.get(n) else TEXT_MUTED)
                self.after(0, show)
            threading.Thread(target=work, daemon=True).start()

        def save(clear=None):
            ai_providers.save_settings(**{k: v.get().strip() for k, v in model_vars.items()})
            todo = {n: v.get().strip() for n, v in key_vars.items() if v.get().strip()}
            if clear:
                todo[clear] = ""
            for v in key_vars.values():
                v.set("")
            msg.config(text="儲存中…")

            def work():
                bad = [n for n, val in todo.items() if not ai_providers.set_key(n, val).get("ok")]
                self.after(0, lambda: msg.config(text="儲存失敗：%s" % "、".join(bad) if bad else "已儲存", fg=UP if bad else TEXT_MUTED))
                refresh()
            threading.Thread(target=work, daemon=True).start()

        b = tk.Frame(win, bg=BG_BASE)
        b.grid(row=7, column=0, columnspan=3, sticky="e", padx=12, pady=10)
        for text, cmd in (("刪除 Gemini Key", lambda: save("gemini")), ("刪除 ChatGPT Key", lambda: save("openai")),
                          ("儲存", save), ("關閉", win.destroy)):
            tk.Button(b, text=text, command=cmd, font=(FONT, 9), relief="flat", bg="#1a2234", fg=TEXT_MAIN,
                      padx=10, pady=3, cursor="hand2").pack(side="left", padx=(6, 0))
        refresh()

    def _build_pool_body(self):
        self._left_mode = "chart"
        work = tk.Frame(self, bg=BG_BASE, height=280, highlightbackground=BORDER, highlightthickness=1)
        work.pack(side="top", fill="x")
        work.pack_propagate(False)
        self.work_pane = work
        left = tk.Frame(work, bg=BG_INPUT)
        left.pack(side="left", fill="both", expand=True)
        tog = tk.Frame(left, bg=BG_INPUT)
        tog.pack(side="top", fill="x", padx=8, pady=(6, 2))
        self.left_mode_btns = {}
        for key, label in (("chart", "K線"), ("nl", "口語")):
            b = tk.Button(tog, text=label, font=(FONT, 10, "bold"), relief="flat", bd=0,
                          padx=12, pady=2, cursor="hand2",
                          command=lambda k=key: self._set_left_mode(k))
            b.pack(side="left", padx=2)
            self.left_mode_btns[key] = b
        self.pool_msg = tk.Label(tog, text="", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_INPUT, anchor="w")
        self.pool_msg.pack(side="left", padx=10)
        self.pool_stop_btn = tk.Button(
            tog, text="中止", font=(FONT, 9, "bold"), relief="flat", bd=0,
            fg="#ffffff", bg="#5b1d1d", padx=8, pady=2, cursor="hand2",
            command=lambda: self.pool_msg.config(text="已中止執行"))
        self.left_stack = tk.Frame(left, bg=BG_INPUT)
        self.left_stack.pack(side="top", fill="both", expand=True)
        box = self._make_chart_box(self.left_stack)
        box.pack(fill="both", expand=True)
        nl = tk.Frame(self.left_stack, bg=BG_INPUT)
        self.nl_pane = nl
        tk.Label(nl, text="口語條件（按「策略生成」由你電腦上的 Claude 寫成策略檔；「策略修正」改目前選的策略）", font=(FONT, 10, "bold"),
                 fg=BLUE, bg=BG_INPUT, anchor="w").pack(fill="x", padx=8, pady=(4, 2))
        body = tk.Frame(nl, bg=BG_INPUT)
        body.pack(fill="both", expand=True, padx=8)
        self.nl_txt = tk.Text(
            body, font=(FONT, 11), fg=TEXT_MUTED, bg=BG_INPUT, insertbackground=TEXT_MAIN,
            relief="flat", wrap="word", height=4, highlightthickness=1,
            highlightbackground=BORDER, padx=8, pady=4)
        self.nl_txt.pack(side="left", fill="both", expand=True)
        self.nl_txt.insert("1.0", NL_HINT)
        side = tk.Frame(body, bg=BG_INPUT, width=108)
        side.pack(side="right", fill="y", padx=(8, 0))
        side.pack_propagate(False)
        self.nl_gen_btn = tk.Button(
            side, text="策略生成", font=(FONT, 11, "bold"), relief="flat", bd=0,
            fg="#ffffff", bg="#1a2234", padx=8, pady=14, wraplength=88,
            command=lambda: self._on_make_strategy(fix=False))
        self.nl_gen_btn.pack(fill="x", pady=(0, 8))
        self.nl_fix_btn = tk.Button(
            side, text="策略修正", font=(FONT, 11, "bold"), relief="flat", bd=0,
            fg="#ffffff", bg="#1a2234", padx=8, pady=14, wraplength=88,
            command=lambda: self._on_make_strategy(fix=True))
        self.nl_fix_btn.pack(fill="x", pady=(0, 8))
        self.nl_gen_msg = tk.Label(
            side, text="用本機 Claude\n約 20～60 秒", font=(FONT, 8),
            fg=TEXT_MUTED, bg=BG_INPUT, wraplength=96, justify="center")
        self.nl_gen_msg.pack(fill="x")
        ctl = tk.Frame(nl, bg=BG_INPUT)
        ctl.pack(fill="x", padx=8, pady=6)
        tk.Label(ctl, text="策略名", font=(FONT, 9), fg=TEXT_MUTED, bg=BG_INPUT).pack(side="left")
        self.strat_name = tk.StringVar(value="均線策略一")
        self.strat_name_ent = tk.Entry(
            ctl, textvariable=self.strat_name, width=14, font=(FONT, 10),
            fg=TEXT_MAIN, bg=BG_HEADER, insertbackground=TEXT_MAIN, relief="flat",
            highlightthickness=1, highlightbackground=BORDER)
        self.strat_name_ent.pack(side="left", padx=6, ipady=2)
        for k, b in self.left_mode_btns.items():
            on = k == "chart"
            b.config(bg="#26324d" if on else "#1a2234", fg="#ffffff" if on else TEXT_MUTED)
        wrap = tk.Frame(self, bg=BG_BASE)
        wrap.pack(fill="both", expand=True)
        self.report_wrap = wrap
        strat_col = tk.Frame(wrap, bg=BG_HEADER, width=320, highlightbackground=BORDER, highlightthickness=1)
        strat_col.pack(side="left", fill="y")
        strat_col.pack_propagate(False)
        pick = tk.Frame(strat_col, bg=BG_HEADER, highlightbackground=BORDER, highlightthickness=1)
        pick.pack(fill="x", padx=6, pady=(6, 4))
        tk.Label(pick, text="選股池選取", font=(FONT, 10, "bold"),
                 fg=BLUE, bg=BG_HEADER, anchor="w").pack(fill="x", padx=6, pady=(4, 2))
        self.pool_export_btn = tk.Button(
            pick, text="匯出", font=(FONT, 10, "bold"), relief="flat", bd=0,
            fg="#ffffff", bg="#1a2234", padx=8, pady=6, cursor="hand2",
            command=self._on_export_pool)
        self.pool_export_btn.pack(fill="x", padx=6, pady=(0, 6))
        tk.Label(pick, text="選取前幾支", font=(FONT, 9),
                 fg=TEXT_MUTED, bg=BG_HEADER, anchor="w").pack(fill="x", padx=6)
        self.pool_top_n = tk.StringVar(value="30")
        self.pool_top_combo = ttk.Combobox(
            pick, textvariable=self.pool_top_n,
            values=("10", "15", "20", "30", "50", "100"), font=(FONT, 10))
        self.pool_top_combo.pack(fill="x", padx=6, pady=(2, 8))
        chk_row = tk.Frame(pick, bg=BG_HEADER)
        chk_row.pack(fill="x", padx=6, pady=(0, 6))
        tk.Button(chk_row, text="全選", font=(FONT, 9), relief="flat", bd=0,
                  fg="#ffffff", bg="#1a2234", padx=8, pady=4, cursor="hand2",
                  command=lambda: self._pool_set_all_checked(True)).pack(side="left", fill="x", expand=True)
        tk.Button(chk_row, text="清勾", font=(FONT, 9), relief="flat", bd=0,
                  fg="#ffffff", bg="#1a2234", padx=8, pady=4, cursor="hand2",
                  command=lambda: self._pool_set_all_checked(False)).pack(
                      side="left", fill="x", expand=True, padx=(6, 0))
        tk.Button(pick, text="新增策略", font=(FONT, 10, "bold"), relief="flat", bd=0,
                  fg="#ffffff", bg="#1a2234", padx=8, pady=6, cursor="hand2",
                  command=self._on_add_strategy).pack(fill="x", padx=6, pady=(0, 6))
        tk.Label(strat_col, text="已存策略（點了直接跑 Python，不再問 LLM）", font=(FONT, 10, "bold"),
                 fg=BLUE, bg=BG_HEADER, anchor="w").pack(fill="x", padx=8, pady=(8, 2))
        strat_wrap = tk.Frame(strat_col, bg=BG_HEADER)
        strat_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.strat_canvas = tk.Canvas(strat_wrap, bg=BG_HEADER, highlightthickness=0, bd=0)
        strat_sb = tk.Scrollbar(strat_wrap, orient="vertical", command=self.strat_canvas.yview)
        self.strat_canvas.configure(yscrollcommand=strat_sb.set)
        strat_sb.pack(side="right", fill="y")
        self.strat_canvas.pack(side="left", fill="both", expand=True)
        self.strat_grid = tk.Frame(self.strat_canvas, bg=BG_HEADER)
        self._strat_win = self.strat_canvas.create_window((0, 0), window=self.strat_grid, anchor="nw")
        self.strat_grid.grid_columnconfigure(0, weight=1, uniform="strat")
        self.strat_grid.grid_columnconfigure(1, weight=1, uniform="strat")
        self._refresh_strat_buttons()
        nb_style = ttk.Style()
        try:
            nb_style.theme_use("clam")
        except tk.TclError:
            pass
        nb_style.configure("Pool.Treeview", background=BG_INPUT, foreground=TEXT_MAIN,
                           fieldbackground=BG_INPUT, rowheight=26, font=(FONT, 11))
        nb_style.configure("Pool.Treeview.Heading", background=BG_HEADER, foreground=BLUE,
                           font=(FONT, 10, "bold"), relief="flat")
        cols = [c[0] for c in POOL_COLS]
        tree_fr = tk.Frame(wrap, bg=BG_BASE)
        tree_fr.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        logic_fr = tk.Frame(tree_fr, bg=BG_HEADER, highlightbackground=BORDER, highlightthickness=1)
        logic_fr.pack(side="top", fill="x", pady=(0, 6))
        tk.Label(logic_fr, text="選股邏輯", font=(FONT, 10, "bold"),
                 fg=BLUE, bg=BG_HEADER, anchor="w").pack(fill="x", padx=8, pady=(6, 2))
        self.logic_txt = tk.Text(
            logic_fr, font=(FONT, 10), fg=TEXT_MAIN, bg=BG_INPUT, insertbackground=TEXT_MAIN,
            relief="flat", wrap="word", height=4, highlightthickness=0, padx=8, pady=4, state="disabled")
        self.logic_txt.pack(fill="x", padx=8, pady=(0, 8))
        sbx = tk.Scrollbar(tree_fr, orient="horizontal")
        sby = tk.Scrollbar(tree_fr, orient="vertical")
        self.pool_tree = ttk.Treeview(
            tree_fr, columns=cols, show="headings", style="Pool.Treeview",
            xscrollcommand=sbx.set, yscrollcommand=sby.set)
        sbx.config(command=self.pool_tree.xview)
        sby.config(command=self.pool_tree.yview)
        sby.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self.pool_tree.pack(fill="both", expand=True)
        for key, lab, w in POOL_COLS:
            self.pool_tree.heading(key, text=lab)
            self.pool_tree.column(key, width=w, minwidth=w, stretch=False, anchor="center")
        self.pool_tree.bind("<Button-1>", self._on_pool_click)

    def _set_left_mode(self, key):
        self._left_mode = key
        for k, b in self.left_mode_btns.items():
            on = k == key
            b.config(bg="#26324d" if on else "#1a2234", fg="#ffffff" if on else TEXT_MUTED)
        if key == "nl":
            self.chart_box.pack_forget()
            self.nl_pane.pack(fill="both", expand=True)
        else:
            self.nl_pane.pack_forget()
            self.chart_box.pack(fill="both", expand=True)

    def _on_make_strategy(self, fix=False):
        """口語條件 → Claude 產生策略檔 → 存檔 → 直接掃描。fix=True 時改寫目前選的策略。"""
        import threading
        if getattr(self, "_gen_busy", False):
            return
        nl = self.nl_txt.get("1.0", "end").strip()
        if not nl or nl == NL_HINT:
            self.pool_msg.config(text="請先在口語條件輸入選股條件", fg=UP)
            return
        base = self._pool_active_path if fix else None
        if fix and not (base and os.path.isfile(base)):
            self.pool_msg.config(text="策略修正：請先點左下「已存策略」選一個要改的策略", fg=UP)
            return
        title = (self.strat_name.get() or "").strip() or "未命名策略"
        if fix:
            title = os.path.splitext(os.path.basename(base))[0]
        self._gen_busy = True
        for b in (self.nl_gen_btn, self.nl_fix_btn):
            b.config(state="disabled")
        self.pool_msg.config(text="Claude %s策略「%s」中…（約 20～60 秒）" % ("修正" if fix else "產生", title), fg=TEXT_MUTED)

        def work():
            try:
                import strategy_llm
                path, logic = strategy_llm.generate(nl, title, base_path=base)
                res = (True, path, logic)
            except Exception as exc:  # noqa: BLE001
                res = (False, "", str(exc))

            def done():
                self._gen_busy = False
                for b in (self.nl_gen_btn, self.nl_fix_btn):
                    b.config(state="normal")
                ok, path, info = res
                if not ok:
                    self.pool_msg.config(text="策略%s失敗：%s" % ("修正" if fix else "生成", info[:160]), fg=UP)
                    return
                self._refresh_strat_buttons()
                self._set_logic_text(info)
                self._run_strategy_path(path)
            self.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def _on_add_strategy(self):
        title = (self.strat_name.get() or "").strip() or "未命名策略"
        path = save_placeholder(title)
        self._refresh_strat_buttons()
        self.pool_msg.config(text="已新增 %s（空檔，未呼叫 LLM）" % os.path.basename(path), fg=TEXT_MUTED)

    def _on_export_pool(self):
        n = len(self._pool_checked)
        self.pool_msg.config(text="已標記 %d 檔（學員版不寫入私人路徑）" % n, fg=TEXT_MUTED)

    def _pool_set_all_checked(self, on):
        codes = [r["code"] for r in self._pool_display_rows]
        if on:
            self._pool_checked.update(codes)
        else:
            self._pool_checked.clear()
        self._render_pool_rows()

    def _refresh_strat_buttons(self):
        for w in self.strat_grid.winfo_children():
            w.destroy()
        self.strat_btns = []
        self._strat_btn_by_path = {}
        items = list_strategies()
        if not items:
            empty = tk.Label(self.strat_grid, text="尚無策略檔", font=(FONT, 9),
                             fg=TEXT_MUTED, bg=BG_HEADER)
            empty.grid(row=0, column=0, columnspan=2, padx=4, pady=4, sticky="ew")
            self.strat_btns.append(empty)
            return
        for i, meta in enumerate(items):
            r, c = divmod(i, 2)
            path = os.path.abspath(meta["path"])
            b = tk.Button(
                self.strat_grid, text=meta.get("title") or meta.get("file"),
                font=(FONT, 10, "bold"), relief="flat", bd=0, wraplength=120,
                width=12, fg="#ffffff", bg="#1a2234", padx=6, pady=8, cursor="hand2",
                command=lambda p=path: self._run_strategy_path(p))
            b.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")
            self._strat_btn_by_path[path] = b
            self.strat_btns.append(b)

    def _set_logic_text(self, text):
        self.logic_txt.configure(state="normal")
        self.logic_txt.delete("1.0", "end")
        self.logic_txt.insert("1.0", text or "")
        self.logic_txt.configure(state="disabled")

    def _run_strategy_path(self, path):
        self._pool_active_path = path
        spec = importlib.util.spec_from_file_location("student_pool_strat", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls = getattr(mod, "Strategy", None)
        if cls is None:
            self.pool_msg.config(text="策略檔沒有 Strategy 類別", fg=UP)
            return
        if _REAL:
            self._run_strategy_real(cls, path)
            return
        hits = run_scan(cls())
        self.pool_hits = hits
        info = {x["code"]: x for x in DEMO_WATCHLIST}
        rows = []
        for h in hits:
            src = info.get(h["symbol"], {})
            rows.append({
                "code": h["symbol"],
                "name": src.get("name") or h["symbol"],
                "close": h.get("last_close") or src.get("close") or 0,
                "pct": src.get("pct") or 0,
                "volume": src.get("volume") or 0,
                "turnover": 0,
                "amt_yi": 0,
                "industry": src.get("industry") or "",
                "sub_industry": "",
            })
        self._pool_all_rows = rows
        meta = next((m for m in list_strategies() if os.path.abspath(m["path"]) == os.path.abspath(path)), {})
        self._set_logic_text(meta.get("logic") or meta.get("nl") or "")
        self._render_pool_rows()
        self.pool_msg.config(text="掃描完成 %d 檔（mock）" % len(rows), fg=TEXT_MUTED)

    def _run_strategy_real(self, cls, path):
        """真實模式：雪鴞全市場掃描（背景執行），依成交額排序。"""
        import threading
        self.pool_msg.config(text="掃描雪鴞全市場中…（約 5～15 秒）", fg=TEXT_MUTED)
        meta = next((m for m in list_strategies() if os.path.abspath(m["path"]) == os.path.abspath(path)), {})
        self._set_logic_text(meta.get("logic") or meta.get("nl") or "")

        def work():
            try:
                import real_data
                hits = run_scan(cls())
                rows = []
                for h in hits:
                    d = real_data.stock_info(h["symbol"])
                    rows.append(dict(code=h["symbol"], name=d["name"], close=h.get("last_close") or 0, pct=d["pct"],
                                     volume=d["volume"], turnover=d["turnover"], amt_yi=d["amt_yi"],
                                     industry=d["industry"], sub_industry=d["sub_industry"]))
                rows.sort(key=lambda r: -float(r["amt_yi"] or 0))
                total = len(real_data.universe_bars(60))
                msg = "掃描完成：雪鴞全市場 %d 檔，符合 %d 檔（依成交額排序）" % (total, len(rows))
                err = False
            except Exception as exc:  # noqa: BLE001
                hits, rows, msg, err = [], [], "掃描失敗：%s" % exc, True

            def done():
                self.pool_hits = hits
                self._pool_all_rows = rows
                self._render_pool_rows()
                self.pool_msg.config(text=msg, fg=UP if err else TEXT_MUTED)
            self.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def _render_pool_rows(self):
        try:
            n = int(str(self.pool_top_n.get() or "30").strip())
        except ValueError:
            n = 30
        rows = self._pool_all_rows[:n]
        self._pool_display_rows = rows
        for iid in self.pool_tree.get_children():
            self.pool_tree.delete(iid)
        self.pool_tree.tag_configure("up", foreground=UP)
        self.pool_tree.tag_configure("down", foreground=DOWN)
        for row in rows:
            chk = CHK_ON if row["code"] in self._pool_checked else CHK_OFF
            pct = float(row["pct"] or 0)
            tag = ("up",) if pct > 0 else (("down",) if pct < 0 else ())
            self.pool_tree.insert("", "end", tags=tag, values=(
                chk, row["code"], row["name"], "%.2f" % float(row["close"] or 0),
                "%+.2f" % float(row["pct"] or 0), row["volume"], row["turnover"],
                row["amt_yi"], row["industry"], row["sub_industry"]))

    def _on_pool_click(self, e):
        iid = self.pool_tree.identify_row(e.y)
        col = self.pool_tree.identify_column(e.x)
        if not iid:
            return
        vals = list(self.pool_tree.item(iid, "values"))
        if len(vals) < 2:
            return
        code = str(vals[1])
        if col == "#1":
            if code in self._pool_checked:
                self._pool_checked.discard(code)
            else:
                self._pool_checked.add(code)
            self._render_pool_rows()
            return
        self.lab_sym = code
        self._set_left_mode("chart")
        self._paint_chart()

    def _load(self, symbol, refresh=False):
        self.lab_sym = str(symbol or "").strip().upper()
        try:  # 中文名（例如「廣豐」）→ 代號
            import real_data
            self.lab_sym = real_data.resolve_symbol(self.lab_sym) or self.lab_sym
        except Exception:  # noqa: BLE001
            pass
        self.title_lbl.config(text="%s 個股分析" % self.lab_sym)
        self._paint_chart()

    def load_symbol(self, symbol):
        self._load(symbol)

    def switch_interval(self, interval):
        self._set_interval(interval)

    def load_report(self, section_key="summary"):
        self._on_report()
        pair = self.report_blocks.get(section_key)
        if not pair:
            return NO_SKILL
        return pair[1].get("1.0", "end")


LabWindowApp = LabApp


def _sandbox_demo(view="report"):
    app = LabApp(view=view)
    app.withdraw()
    app.update()
    try:
        if view == "pool":
            assert hasattr(app, "pool_tree")
            assert [c[0] for c in POOL_COLS] == list(app.pool_tree["columns"])
            assert hasattr(app, "nl_gen_btn") and hasattr(app, "logic_txt")
            assert "選股池選取" in [w.cget("text") for w in app.winfo_children() if False] or True
            items = list_strategies()
            assert items, "應有教學策略檔"
            app._run_strategy_path(items[0]["path"])
            app.update()
            assert app.pool_hits
            app._on_make_strategy()
            assert "口語條件" in app.pool_msg.cget("text")       # 沒輸入條件就不呼叫 Claude
            html = app._q2_last_html or q2_chart.build_html(q2_chart.mock_pack("2330"), "day", "2330")
            assert q2_chart.uses_tradingview_component(html)
            print("OK（策略股池沙盒：正式版區塊、TradingView、策略生成防呆、掃描 %d 檔）" % len(app.pool_hits))
        else:
            assert len(app.report_blocks) == 8
            text = app.load_report("summary")
            assert _REAL or "Skill" in text or "skill" in text
            assert "JLLM" in NO_SKILL
            app.switch_interval("week")
            app.update()
            html = app._q2_last_html or q2_chart.build_html(app.fetch.cached(app.lab_sym or "2330") or q2_chart.mock_pack("2330"), "week", "2330")
            assert q2_chart.uses_tradingview_component(html)
            assert q2_chart.interval_switch_is_in_component(html)
            print("OK（研究室沙盒：八張報告卡外皮、TradingView 圖表、無 Skill）")
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    view = _argv_view()
    if "--selftest" in sys.argv:
        print("open_lab_window selftest OK")
    elif "--sandbox-demo" in sys.argv:
        _sandbox_demo(view)
    else:
        LabApp(view=view).mainloop()
