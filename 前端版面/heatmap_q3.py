# -*- coding: utf-8 -*-
"""
戰情室 Q3：市場熱力圖（Finviz 風格 treemap），純 tkinter Canvas，不需任何第三方套件。

  * 方塊「面積」= 成交量（可切換為市值）；方塊「顏色」= 漲跌幅（-3% ~ +3% 之間漸層，超過就封頂）
  * 階層：產業大類 SECTOR > 子產業 INDUSTRY > 個股；排版用 squarified treemap（Bruls 2000），
    讓方塊盡量接近正方形，而不是細長條。
  * 標籤：代號 + 漲跌幅；方塊太小就自動省略（小到放不下代號就完全不寫字）。
  * 滑鼠移到方塊上，下方狀態列顯示該檔的詳細資料。
  * 配色預設台股慣例（紅漲綠跌）；按鈕可切成 Finviz 慣例（綠漲紅跌）。
  * 只畫圖、不碰任何帳號與下單；資料由外部用 set_data() 餵入。目前資料來源是下方的範例資料。

資料格式（每檔一個 dict）：
  sym 代號, name 名稱, sector 大類, industry 子產業, price 現價, chg 漲跌幅(%),
  vol 成交量(百萬股), cap 市值(十億美元)
"""
import tkinter as tk
import tkinter.font as tkfont

FONT = "Microsoft JhengHei"

BG = "#0b0e17"
PANEL = "#101520"
GAP = "#0b0e17"          # 方塊之間的縫隙色（深色底，同 Finviz 作法）
TEXT_MUTED = "#8b95a7"
HEADER_BG = "#1b2233"
HEADER_FG = "#e2e8f0"
IND_FG = "#aab3c5"

CAP_PCT = 3.0            # 顏色在 ±3% 封頂

# 顏色錨點：0% / 1% / 2% / 3%（Finviz 圖例的 7 格色）
NEUTRAL = (65, 69, 84)
GREENS = [(65, 69, 84), (53, 118, 78), (47, 158, 79), (48, 204, 90)]
REDS = [(65, 69, 84), (139, 68, 78), (191, 64, 69), (246, 53, 56)]


# ---------------------------------------------------------------- 範例資料
# (代號, 名稱, 大類, 子產業, 現價, 漲跌%, 成交量(百萬股), 市值(十億美元))  —— 純屬示意數字，不是真實行情
_SAMPLE = [
    ("NVDA", "輝達", "TECHNOLOGY", "Semiconductors", 188.2, 2.27, 190, 4600),
    ("AVGO", "博通", "TECHNOLOGY", "Semiconductors", 176.4, 2.85, 28, 830),
    ("AMD", "超微", "TECHNOLOGY", "Semiconductors", 139.0, -1.12, 48, 225),
    ("MU", "美光", "TECHNOLOGY", "Semiconductors", 104.2, -1.65, 24, 116),
    ("INTC", "Intel", "TECHNOLOGY", "Semiconductors", 24.9, -1.10, 82, 108),
    ("QCOM", "高通", "TECHNOLOGY", "Semiconductors", 166.3, -0.45, 9, 183),
    ("ARM", "安謀", "TECHNOLOGY", "Semiconductors", 142.8, 3.10, 6, 150),
    ("MRVL", "Marvell", "TECHNOLOGY", "Semiconductors", 92.4, 1.95, 11, 80),
    ("SMCI", "美超微", "TECHNOLOGY", "Semiconductors", 24.6, -3.40, 36, 14),
    ("MSFT", "微軟", "TECHNOLOGY", "Software", 419.5, -0.35, 21, 3120),
    ("ORCL", "Oracle", "TECHNOLOGY", "Software", 188.6, 2.15, 14, 520),
    ("PLTR", "Palantir", "TECHNOLOGY", "Software", 61.8, 4.92, 62, 145),
    ("CRM", "Salesforce", "TECHNOLOGY", "Software", 332.1, 0.82, 6, 320),
    ("SNOW", "Snowflake", "TECHNOLOGY", "Software", 168.5, 3.60, 5, 56),
    ("CRWD", "CrowdStrike", "TECHNOLOGY", "Software", 356.4, 2.30, 3.5, 88),
    ("PANW", "Palo Alto", "TECHNOLOGY", "Software", 392.0, 1.12, 4, 128),
    ("ADBE", "Adobe", "TECHNOLOGY", "Software", 455.0, -0.80, 3, 200),
    ("AAPL", "蘋果", "TECHNOLOGY", "Consumer Electronics", 227.4, 0.62, 52, 3450),
    ("CSCO", "思科", "TECHNOLOGY", "Hardware", 66.2, 0.30, 20, 262),
    ("GOOGL", "Google", "COMMUNICATION SERVICES", "Internet Content", 183.2, 1.20, 30, 2250),
    ("META", "Meta", "COMMUNICATION SERVICES", "Internet Content", 584.0, -1.35, 12, 1480),
    ("NFLX", "Netflix", "COMMUNICATION SERVICES", "Entertainment", 818.5, 1.45, 3.2, 350),
    ("DIS", "迪士尼", "COMMUNICATION SERVICES", "Entertainment", 112.6, 4.10, 11, 205),
    ("T", "AT&T", "COMMUNICATION SERVICES", "Telecom", 23.4, 0.15, 30, 168),
    ("VZ", "Verizon", "COMMUNICATION SERVICES", "Telecom", 43.1, -0.25, 17, 181),
    ("AMZN", "亞馬遜", "CONSUMER CYCLICAL", "Internet Retail", 210.8, 1.80, 36, 2240),
    ("TSLA", "特斯拉", "CONSUMER CYCLICAL", "Auto Manufacturers", 344.5, 2.95, 85, 1100),
    ("F", "福特", "CONSUMER CYCLICAL", "Auto Manufacturers", 10.6, -2.20, 55, 42),
    ("GM", "通用", "CONSUMER CYCLICAL", "Auto Manufacturers", 52.3, -0.60, 11, 51),
    ("HD", "家得寶", "CONSUMER CYCLICAL", "Home Improvement", 398.0, 0.40, 3.5, 395),
    ("MCD", "麥當勞", "CONSUMER CYCLICAL", "Restaurants", 296.0, -0.20, 3, 212),
    ("SBUX", "星巴克", "CONSUMER CYCLICAL", "Restaurants", 92.0, 1.05, 8, 105),
    ("JPM", "摩根大通", "FINANCIAL", "Banks", 242.8, 1.55, 9, 690),
    ("BAC", "美國銀行", "FINANCIAL", "Banks", 44.6, 1.10, 38, 340),
    ("WFC", "富國銀行", "FINANCIAL", "Banks", 74.2, 0.85, 16, 245),
    ("C", "花旗", "FINANCIAL", "Banks", 69.5, 1.40, 15, 130),
    ("GS", "高盛", "FINANCIAL", "Capital Markets", 589.0, 1.80, 2.2, 185),
    ("MS", "摩根士丹利", "FINANCIAL", "Capital Markets", 128.0, 1.25, 6, 205),
    ("COIN", "Coinbase", "FINANCIAL", "Capital Markets", 308.5, 6.40, 11, 78),
    ("V", "Visa", "FINANCIAL", "Credit Services", 310.4, 0.50, 6, 600),
    ("MA", "萬事達", "FINANCIAL", "Credit Services", 520.0, 0.35, 3, 480),
    ("PYPL", "PayPal", "FINANCIAL", "Credit Services", 78.5, -1.80, 13, 80),
    ("LLY", "禮來製藥", "HEALTHCARE", "Drug Manufacturers", 812.0, -1.85, 3.6, 770),
    ("PFE", "輝瑞", "HEALTHCARE", "Drug Manufacturers", 25.8, -0.90, 40, 146),
    ("MRK", "默沙東", "HEALTHCARE", "Drug Manufacturers", 98.0, 0.20, 9, 248),
    ("ABBV", "艾伯維", "HEALTHCARE", "Drug Manufacturers", 188.0, 0.55, 6, 332),
    ("UNH", "聯合健康", "HEALTHCARE", "Healthcare Plans", 605.5, 0.95, 4, 560),
    ("WMT", "沃爾瑪", "CONSUMER DEFENSIVE", "Discount Stores", 85.4, 0.75, 18, 685),
    ("COST", "好市多", "CONSUMER DEFENSIVE", "Discount Stores", 938.0, 1.25, 2, 416),
    ("KO", "可口可樂", "CONSUMER DEFENSIVE", "Beverages", 63.0, -0.15, 14, 272),
    ("PEP", "百事", "CONSUMER DEFENSIVE", "Beverages", 149.0, 0.10, 6, 205),
    ("XOM", "埃克森美孚", "ENERGY", "Oil & Gas Integrated", 112.0, -2.40, 15, 480),
    ("CVX", "雪佛龍", "ENERGY", "Oil & Gas Integrated", 152.0, -1.95, 8, 280),
    ("OXY", "西方石油", "ENERGY", "Oil & Gas E&P", 44.0, -3.20, 12, 41),
    ("BA", "波音", "INDUSTRIALS", "Aerospace & Defense", 172.0, 0.90, 9, 130),
    ("CAT", "開拓重工", "INDUSTRIALS", "Machinery", 365.0, 1.65, 2.5, 175),
    ("GE", "奇異", "INDUSTRIALS", "Aerospace & Defense", 195.0, 0.45, 5, 205),
]
_KEYS = ("sym", "name", "sector", "industry", "price", "chg", "vol", "cap")


def sample_rows():
    return [dict(zip(_KEYS, r)) for r in _SAMPLE]


# ---------------------------------------------------------------- 演算法
def squarify(values, x, y, w, h):
    """Squarified treemap（Bruls, Huizing, van Wijk 2000）。
    values：由大到小排序、且總和 = w*h 的面積值；回傳與 values 同順序的 (x, y, w, h)。"""
    rects = []
    vals = list(values)
    i = 0
    while i < len(vals):
        side = min(w, h)
        row = [vals[i]]
        j = i + 1

        def worst(r):
            s = float(sum(r))
            if s <= 0 or side <= 0:
                return float("inf")
            return max(max(side * side * v / (s * s), s * s / (side * side * v))
                       for v in r if v > 0)

        while j < len(vals) and worst(row + [vals[j]]) <= worst(row):
            row.append(vals[j])
            j += 1
        s = float(sum(row))
        if w >= h:                       # 沿左邊切一條直條
            cw = s / h if h > 0 else 0
            cy = y
            for v in row:
                ch = v / cw if cw > 0 else 0
                rects.append((x, cy, cw, ch))
                cy += ch
            x += cw
            w -= cw
        else:                            # 沿上邊切一條橫條
            rh = s / w if w > 0 else 0
            cx = x
            for v in row:
                cw = v / rh if rh > 0 else 0
                rects.append((cx, y, cw, rh))
                cx += cw
            y += rh
            h -= rh
        i = j
    return rects


def _lerp(a, b, t):
    return tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))


def change_color(chg, green_up=False, cap=CAP_PCT):
    """漲跌幅 → 顏色。0% 是深灰藍，往 ±cap 逐步加深；超過 cap 一律封頂。"""
    up = chg >= 0
    anchors = GREENS if (up == green_up) else REDS
    m = min(abs(chg), cap) / cap * (len(anchors) - 1)
    k = min(int(m), len(anchors) - 2)
    r, g, b = _lerp(anchors[k], anchors[k + 1], m - k)
    return "#%02x%02x%02x" % (r, g, b)


def build_layout(rows, size_key, width, height, hdr_sector=15, hdr_ind=11):
    """回傳 (groups, leaves)：groups = [(kind, name, x,y,w,h)]、leaves = [(row, x,y,w,h)]。
    階層：大類 > 子產業 > 個股；每一層都以該層加總值決定面積，再用 squarify 排版。"""
    tree = {}
    for r in rows:
        v = r.get(size_key) or 0
        if v <= 0:
            continue
        tree.setdefault(r["sector"], {}).setdefault(r["industry"], []).append(r)

    def total(rs):
        return sum(r[size_key] for r in rs)

    groups, leaves = [], []

    def place(items, x, y, w, h):
        """items = [(value, payload)]，由大到小排版，回傳 [(payload, rect)]。"""
        items = sorted(items, key=lambda t: -t[0])
        s = sum(v for v, _ in items)
        if s <= 0 or w <= 0 or h <= 0:
            return []
        areas = [v / s * w * h for v, _ in items]
        return [(p, rc) for (_, p), rc in zip(items, squarify(areas, x, y, w, h))]

    sectors = [(sum(total(rs) for rs in inds.values()), (name, inds)) for name, inds in tree.items()]
    for (sname, inds), (sx, sy, sw, sh) in place(sectors, 0, 0, width, height):
        hs = hdr_sector if (sh >= 34 and sw >= 46) else 0
        if hs:
            groups.append(("sector", sname, sx, sy, sw, hs))
        ix, iy, iw, ih = sx, sy + hs, sw, sh - hs
        inds_items = [(total(rs), (iname, rs)) for iname, rs in inds.items()]
        for (iname, rs), (gx, gy, gw, gh) in place(inds_items, ix, iy, iw, ih):
            hi = hdr_ind if (gh >= 40 and gw >= 60 and len(inds) > 1) else 0
            if hi:
                groups.append(("industry", iname, gx, gy, gw, hi))
            for r, (lx, ly, lw, lh) in place([(q[size_key], q) for q in rs], gx, gy + hi, gw, gh - hi):
                leaves.append((r, lx, ly, lw, lh))
    return groups, leaves


# ---------------------------------------------------------------- 元件
class HeatmapView(tk.Frame):
    SIZE_MODES = (("vol", "成交量"), ("cap", "市值"))

    def __init__(self, parent, rows=None, on_pick=None):
        super().__init__(parent, bg=PANEL)
        self.on_pick = on_pick
        self.rows = list(rows or [])
        self.size_key = "vol"
        self.green_up = False     # 預設台股慣例：紅漲綠跌
        self._fonts = {}
        self._tiles = []          # [(row, x, y, w, h, item_id)]
        self._hover = None
        self._after = None

        bar = tk.Frame(self, bg=PANEL)
        bar.pack(side="top", fill="x", padx=6, pady=(4, 2))
        tk.Label(bar, text="面積 =", font=(FONT, 9), fg=TEXT_MUTED, bg=PANEL).pack(side="left")
        self.size_btn = self._btn(bar, "", self.toggle_size)
        self.size_btn.pack(side="left", padx=(4, 10))
        tk.Label(bar, text="顏色 = 漲跌幅", font=(FONT, 9), fg=TEXT_MUTED, bg=PANEL).pack(side="left")
        self.color_btn = self._btn(bar, "", self.toggle_color)
        self.color_btn.pack(side="left", padx=(4, 0))
        self.legend = tk.Canvas(bar, width=7 * 34, height=16, bg=PANEL, highlightthickness=0)
        self.legend.pack(side="right")

        self.cv = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.cv.pack(side="top", fill="both", expand=True, padx=4)
        self.info = tk.Label(self, text="", anchor="w", font=(FONT, 9), fg=TEXT_MUTED, bg=PANEL)
        self.info.pack(side="top", fill="x", padx=8, pady=(2, 4))

        self.cv.bind("<Configure>", lambda e: self._schedule())
        self.cv.bind("<Motion>", self._on_motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(None))
        self.cv.bind("<Button-1>", self._on_click)
        self._refresh_buttons()

    # ----- 小工具
    @staticmethod
    def _btn(parent, text, cmd):
        return tk.Button(parent, text=text, command=cmd, font=(FONT, 9, "bold"), fg="#ffffff",
                         bg="#1a2234", activebackground="#26324d", activeforeground="#ffffff",
                         relief="flat", bd=0, padx=8, pady=1, cursor="hand2",
                         highlightbackground="#36405a", highlightthickness=1)

    def _font(self, px, bold=True):
        px = max(6, int(px))
        key = (px, bold)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=FONT, size=-px, weight="bold" if bold else "normal")
        return self._fonts[key]

    @staticmethod
    def _fit(text, font, maxw):
        """文字放不下就截短加「…」，一行放不下也不換行。"""
        if font.measure(text) <= maxw:
            return text
        while len(text) > 1 and font.measure(text + "…") > maxw:
            text = text[:-1]
        return text + "…" if len(text) > 1 else ""

    def _refresh_buttons(self):
        label = dict(self.SIZE_MODES)[self.size_key]
        self.size_btn.config(text="%s ⇄" % label)
        self.color_btn.config(text="綠漲紅跌 ⇄" if self.green_up else "紅漲綠跌 ⇄")
        lg = self.legend
        lg.delete("all")
        for i, c in enumerate((-3, -2, -1, 0, 1, 2, 3)):
            lg.create_rectangle(i * 34, 0, i * 34 + 33, 16, fill=change_color(c, self.green_up), outline="")
            lg.create_text(i * 34 + 17, 8, text="%+d%%" % c if c else "0%", fill="#ffffff",
                           font=(FONT, 8, "bold"))

    # ----- 對外
    def set_data(self, rows):
        self.rows = list(rows)
        self._schedule()

    def toggle_size(self):
        self.size_key = "cap" if self.size_key == "vol" else "vol"
        self._refresh_buttons()
        self._schedule()

    def toggle_color(self):
        self.green_up = not self.green_up
        self._refresh_buttons()
        self._schedule()

    # ----- 繪圖
    def _schedule(self):
        if self._after is None:
            self._after = self.after(40, self._draw)

    def _draw(self):
        self._after = None
        cv = self.cv
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 60 or H < 60:
            return
        cv.delete("all")
        self._tiles, self._hover = [], None
        groups, leaves = build_layout(self.rows, self.size_key, W, H)
        for r, x, y, w, h in leaves:
            fill = change_color(r["chg"], self.green_up)
            item = cv.create_rectangle(x, y, x + w, y + h, fill=fill, outline=GAP, width=1)
            self._tiles.append((r, x, y, w, h, item))
            self._label(r, x, y, w, h)
        for kind, name, x, y, w, h in groups:
            if kind == "sector":
                cv.create_rectangle(x, y, x + w, y + h, fill=HEADER_BG, outline=GAP)
                f = self._font(10)
                cv.create_text(x + 4, y + h / 2, text=self._fit(name, f, w - 8), anchor="w",
                               fill=HEADER_FG, font=f)
            else:
                f = self._font(8, False)
                cv.create_text(x + 3, y + h / 2, text=self._fit(name.upper(), f, w - 6),
                               anchor="w", fill="#e6eaf2", font=f)
        # 外框
        cv.create_rectangle(0, 0, W - 1, H - 1, outline=GAP)

    def _label(self, r, x, y, w, h):
        """標籤隨方塊大小縮放：優先顯示中文名稱，放不下改顯示代號，再放不下就不寫字（Finviz 同作法）。"""
        if w < 22 or h < 13:
            return
        cands = [t for t in (str(r.get("name") or "").strip(), str(r["sym"])) if t]
        label, px = None, 0
        for t in cands:                      # 中文名稱 → 代號，取第一個字級夠大的
            ref = self._font(20).measure(t) or 1
            p = min(30.0, (w - 4) * 20.0 / ref, h * 0.42)
            if p >= 8 or (t == cands[-1] and p >= 7):
                label, px = t, p
                break
        if not label:
            return
        cx, cy = x + w / 2, y + h / 2
        txt = "%+.2f%%" % r["chg"]
        ppx = max(7, px * 0.55)
        if h >= px * 1.9 + 4 and self._font(ppx).measure(txt) <= w - 2:
            self.cv.create_text(cx, cy - px * 0.28, text=label, fill="#ffffff", font=self._font(px))
            self.cv.create_text(cx, cy + px * 0.62, text=txt, fill="#ffffff", font=self._font(ppx, False))
        else:
            self.cv.create_text(cx, cy, text=label, fill="#ffffff", font=self._font(px))

    def _on_click(self, e):
        if self.on_pick is None:
            return
        for t in self._tiles:
            r, x, y, w, h, _item = t
            if x <= e.x < x + w and y <= e.y < y + h:
                self.on_pick(r.get("sym"))
                return

    def _on_motion(self, e):
        for t in self._tiles:
            r, x, y, w, h, item = t
            if x <= e.x < x + w and y <= e.y < y + h:
                self._set_hover(t)
                return
        self._set_hover(None)

    def _set_hover(self, t):
        if t is self._hover:
            return
        self.cv.delete("hl")
        self._hover = t
        if t is None:
            self.info.config(text="")
            return
        r = t[0]
        self.cv.create_rectangle(t[1] + 1, t[2] + 1, t[1] + t[3] - 1, t[2] + t[4] - 1,
                                 outline="#ffffff", width=2, tags="hl")
        self.info.config(
            text="%s %s｜%s › %s｜現價 %.2f｜漲跌 %+.2f%%｜成交量 %s 百萬股｜市值 %s %s" % (
                r["sym"], r["name"], r["sector"], r["industry"], r["price"], r["chg"],
                ("%g" % r["vol"]), ("%g" % r["cap"]), r.get("cap_unit", "十億美元")))


if __name__ == "__main__":       # 單獨預覽：python heatmap_q3.py
    root = tk.Tk()
    root.title("熱力圖預覽（範例資料）")
    root.geometry("1100x520")
    hv = HeatmapView(root, sample_rows())
    hv.pack(fill="both", expand=True)
    root.mainloop()
