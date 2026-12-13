# -*- coding: utf-8 -*-
"""
風控警示「推播設定」視窗：管理行動訊號要送到哪裡。
  • Telegram：可多組（個人或群組），每組可填自己的 Bot Token、Chat ID（使用者 ID／群組 ID）、名稱（群組名）；
    Token／Chat ID 留空＝沿用 Father Bot。可以「從最近訊息挑選」群組，不用自己查 ID。
  • Discord：可多組，每組一個頻道 Webhook 網址。
Token、Webhook 網址存在 Windows 認證管理員（alumi-push），不寫進任何檔案。
用法：push_settings.open_dialog(parent)
"""
import threading
import tkinter as tk
import uuid
from tkinter import messagebox, ttk

import push

FONT = "Microsoft JhengHei"
BG = "#ffffff"
FG_MUTED = "#777777"
BTN = "#3b6ea5"


def _bg(widget, fn, done):
    """背景跑 fn()，完成後在畫面執行 done(結果)。"""
    def work():
        try:
            res = fn()
        except Exception as exc:  # noqa: BLE001
            res = {"ok": False, "msg": str(exc)}
        try:
            widget.after(0, lambda: done(res))
        except tk.TclError:
            pass
    threading.Thread(target=work, daemon=True).start()


def _btn(parent, text, cmd, bg=BTN):
    return tk.Button(parent, text=text, command=cmd, font=(FONT, 10), fg="#ffffff", bg=bg,
                     relief="flat", bd=0, padx=10, pady=3, cursor="hand2")


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("推播設定（行動訊號）")
        self.configure(bg=BG)
        self.geometry("760x460")
        self.minsize(680, 400)
        self.transient(parent)
        self.targets = push.load_targets()
        self.has = {}
        self.father = False

        tk.Label(self, text="行動訊號會同時送到所有「啟用」的目標。Token／Webhook 網址存在 Windows 認證管理員，不寫進檔案。",
                 font=(FONT, 9), fg=FG_MUTED, bg=BG, anchor="w").pack(fill="x", padx=12, pady=(10, 4))

        cols = ("on", "kind", "name", "to", "key")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=8, selectmode="browse")
        for c, t, w in zip(cols, ("啟用", "類型", "名稱（群組名）", "對象（Chat ID）", "Token／Webhook"),
                           (50, 80, 200, 170, 190)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="center" if c in ("on", "kind") else "w")
        self.tree.pack(fill="both", expand=True, padx=12)
        self.tree.bind("<Double-1>", lambda _e: self._edit())

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=12, pady=8)
        _btn(bar, "＋ Telegram", lambda: self._edit(new="telegram"), "#229ED9").pack(side="left", padx=(0, 4))
        _btn(bar, "＋ Discord", lambda: self._edit(new="discord"), "#5865F2").pack(side="left", padx=4)
        _btn(bar, "編輯", self._edit).pack(side="left", padx=4)
        _btn(bar, "啟用／停用", self._toggle).pack(side="left", padx=4)
        _btn(bar, "刪除", self._delete, "#a94442").pack(side="left", padx=4)
        _btn(bar, "關閉", self.destroy, "#888888").pack(side="right", padx=(4, 0))
        _btn(bar, "送測試訊息", self._send_test, "#2f8a3a").pack(side="right", padx=4)
        _btn(bar, "測試連線", self._probe, "#2f8a3a").pack(side="right", padx=4)

        self.status = tk.Label(self, text="", font=(FONT, 9), fg="#333333", bg="#f6f6f6", anchor="nw",
                               justify="left", wraplength=720, height=4)
        self.status.pack(fill="x", padx=12, pady=(0, 10))
        self._render()
        self._refresh_secrets()

    # ---------------------------------------------------------------- 清單
    def _keys(self):
        return ["%s:%s" % ("tg" if t["kind"] == "telegram" else "dc", t["id"]) for t in self.targets]

    def _refresh_secrets(self):
        self._say("讀取認證管理員狀態中…")

        def done(res):
            self.has = res.get("has") or {}
            self.father = bool(res.get("father"))
            self._render()
            self._say("" if res.get("ok") else "讀不到認證管理員：%s" % res.get("msg", ""))
        _bg(self, lambda: push.helper("has_secret", keys=self._keys()), done)

    def _key_text(self, t):
        if t["kind"] == "discord":
            return "已儲存" if self.has.get("dc:%s" % t["id"]) else "⚠ 未設定"
        if self.has.get("tg:%s" % t["id"]):
            return "自訂 Bot Token"
        return "沿用 Father Bot" if self.father else "⚠ 未設定（也沒有 Father Bot）"

    def _render(self):
        self.tree.delete(*self.tree.get_children())
        for t in self.targets:
            to = (t.get("chat_id") or "沿用 Father Bot") if t["kind"] == "telegram" else "頻道 Webhook"
            self.tree.insert("", "end", iid=t["id"], values=(
                "✔" if t.get("enabled") else "—", push.KIND_NAME.get(t["kind"], t["kind"]),
                t.get("name") or "", to, self._key_text(t)))

    def _sel(self):
        s = self.tree.selection()
        if not s:
            messagebox.showinfo("推播設定", "請先在清單點一列。", parent=self)
            return None
        return next((t for t in self.targets if t["id"] == s[0]), None)

    def _save(self):
        push.save_targets(self.targets)
        self._render()

    def _say(self, text):
        try:
            self.status.config(text=text)
        except tk.TclError:
            pass

    def _toggle(self):
        t = self._sel()
        if t:
            t["enabled"] = not t.get("enabled")
            self._save()

    def _delete(self):
        t = self._sel()
        if not t or not messagebox.askyesno("推播設定", "刪除「%s」？（已存的 Token／Webhook 一起清除）" % t.get("name"), parent=self):
            return
        key = "%s:%s" % ("tg" if t["kind"] == "telegram" else "dc", t["id"])
        push.helper("set_secret", key=key, value="")
        self.targets = [x for x in self.targets if x["id"] != t["id"]]
        self._save()

    def _probe(self):
        self._say("測試連線中…")
        _bg(self, push.probe_connection, lambda r: self._say(r[1] if isinstance(r, tuple) else r.get("msg", "")))

    def _send_test(self):
        if not push.enabled_targets():
            self._say("沒有啟用的推播目標。")
            return
        self._say("送測試訊息中…")
        text = "✅ 行動訊號測試\n這是風控警示「推播設定」送出的測試訊息。"
        _bg(self, lambda: push.send_text(text), lambda r: self._say(r[1] if isinstance(r, tuple) else r.get("msg", "")))

    def _edit(self, new=None):
        if new:
            t = {"id": uuid.uuid4().hex[:8], "kind": new, "name": "", "chat_id": "", "enabled": True}
        else:
            t = self._sel()
            if not t:
                return
        EditDialog(self, t, is_new=bool(new))

    def _apply_edit(self, t, is_new):
        if is_new:
            self.targets.append(t)
        self._save()
        self._refresh_secrets()


class EditDialog(tk.Toplevel):
    def __init__(self, owner, t, is_new):
        super().__init__(owner)
        self.owner, self.t, self.is_new = owner, dict(t), is_new
        self.orig = t
        tg = t["kind"] == "telegram"
        self.title(("新增" if is_new else "編輯") + (" Telegram" if tg else " Discord"))
        self.configure(bg=BG)
        self.transient(owner)
        self.grab_set()
        self.resizable(False, False)
        key = "%s:%s" % ("tg" if tg else "dc", t["id"])
        self.key = key
        saved = owner.has.get(key)

        f = tk.Frame(self, bg=BG)
        f.pack(padx=16, pady=12)
        r = 0

        def row(label, widget, hint=""):
            nonlocal r
            tk.Label(f, text=label, font=(FONT, 10), bg=BG, anchor="e").grid(row=r, column=0, sticky="e", pady=4)
            widget.grid(row=r, column=1, sticky="we", pady=4, padx=(6, 0))
            r += 1
            if hint:
                tk.Label(f, text=hint, font=(FONT, 8), fg=FG_MUTED, bg=BG, anchor="w", justify="left",
                         wraplength=420).grid(row=r, column=1, sticky="w", padx=(6, 0))
                r += 1

        self.name_var = tk.StringVar(value=t.get("name", ""))
        row("名稱（群組名）" if tg else "名稱（頻道名）", tk.Entry(f, textvariable=self.name_var, font=(FONT, 10), width=44))

        self.secret_var = tk.StringVar()
        if tg:
            row("Bot Token", tk.Entry(f, textvariable=self.secret_var, font=(FONT, 10), width=44, show="•"),
                ("已儲存自訂 Token；留空＝不變更。" if saved else "留空＝沿用 Father Bot。") +
                "Token 在 Telegram 找 @BotFather 建立機器人取得。")
            self.chat_var = tk.StringVar(value=t.get("chat_id", ""))
            cf = tk.Frame(f, bg=BG)
            tk.Entry(cf, textvariable=self.chat_var, font=(FONT, 10), width=26).pack(side="left")
            _btn(cf, "從最近訊息挑選", self._pick_chat, "#229ED9").pack(side="left", padx=(6, 0))
            row("Chat ID", cf,
                "個人＝使用者 ID（正數）；群組＝群組 ID（-100 開頭）。留空＝沿用 Father Bot 的對象。\n"
                "挑群組：先把機器人加進群組，在群組傳一句「/start@機器人帳號」，再按「從最近訊息挑選」。")
        else:
            row("Webhook 網址", tk.Entry(f, textvariable=self.secret_var, font=(FONT, 10), width=44, show="•"),
                ("已儲存；留空＝不變更。" if saved else "") +
                "Discord 頻道 → 編輯頻道 → 整合 → Webhook → 新 Webhook → 複製 Webhook 網址。")

        self.on_var = tk.BooleanVar(value=bool(t.get("enabled", True)))
        tk.Checkbutton(f, text="啟用（行動訊號會送到這裡）", variable=self.on_var, font=(FONT, 10), bg=BG,
                       activebackground=BG).grid(row=r, column=1, sticky="w", padx=(2, 0), pady=4)
        r += 1

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=16, pady=(0, 12))
        _btn(bar, "儲存", self._ok, "#2f8a3a").pack(side="right", padx=(4, 0))
        _btn(bar, "取消", self.destroy, "#888888").pack(side="right")
        if saved:
            _btn(bar, "清除已存的 Token" if tg else "清除 Webhook", self._clear, "#a94442").pack(side="left")

    def _store_secret(self):
        v = self.secret_var.get().strip()
        if not v:
            return True
        if self.t["kind"] == "discord" and not v.startswith(("https://discord.com/api/webhooks/",
                                                              "https://discordapp.com/api/webhooks/",
                                                              "https://ptb.discord.com/api/webhooks/",
                                                              "https://canary.discord.com/api/webhooks/")):
            messagebox.showerror("推播設定", "這不像 Discord Webhook 網址（應該是 https://discord.com/api/webhooks/… 開頭）。", parent=self)
            return False
        if self.t["kind"] == "telegram" and ":" not in v:
            messagebox.showerror("推播設定", "這不像 Bot Token（格式是 數字:英數字）。", parent=self)
            return False
        res = push.helper("set_secret", key=self.key, value=v)
        if not res.get("ok"):
            messagebox.showerror("推播設定", "存不進認證管理員：%s" % res.get("msg", ""), parent=self)
            return False
        self.secret_var.set("")
        self.owner.has[self.key] = True
        return True

    def _pick_chat(self):
        if not self._store_secret():
            return
        self.config(cursor="watch")

        def done(res):
            self.config(cursor="")
            if not res.get("ok"):
                messagebox.showerror("從最近訊息挑選", res.get("msg", "失敗"), parent=self)
                return
            chats = res.get("chats") or []
            if not chats:
                messagebox.showinfo("從最近訊息挑選",
                                    "@%s 最近沒有收到訊息。\n請先在要通知的群組（或私訊機器人）傳一句「/start@%s」，再按一次。"
                                    % (res.get("bot"), res.get("bot")), parent=self)
                return
            self._choose(res.get("bot"), chats)
        _bg(self, lambda: push.helper("tg_chats", id=self.t["id"]), done)

    def _choose(self, bot, chats):
        w = tk.Toplevel(self)
        w.title("@%s 最近的聊天室" % bot)
        w.configure(bg=BG)
        w.transient(self)
        w.grab_set()
        lb = tk.Listbox(w, font=(FONT, 10), width=56, height=min(12, max(4, len(chats))))
        for c in chats:
            lb.insert("end", "%s｜%s｜%s" % (c["type"], c["title"] or "（沒有名稱）", c["id"]))
        lb.pack(padx=12, pady=10)

        def use(_e=None):
            s = lb.curselection()
            if not s:
                return
            c = chats[s[0]]
            self.chat_var.set(c["id"])
            if not self.name_var.get().strip():
                self.name_var.set(c["title"])
            w.destroy()
        lb.bind("<Double-1>", use)
        _btn(w, "使用這個", use, "#2f8a3a").pack(pady=(0, 10))

    def _clear(self):
        if not messagebox.askyesno("推播設定", "清除已存在認證管理員的%s？" % ("Token" if self.t["kind"] == "telegram" else "Webhook 網址"), parent=self):
            return
        push.helper("set_secret", key=self.key, value="")
        self.owner.has[self.key] = False
        self.owner._render()
        self.destroy()

    def _ok(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("推播設定", "請填名稱。", parent=self)
            return
        if self.t["kind"] == "discord" and not self.secret_var.get().strip() and not self.owner.has.get(self.key):
            messagebox.showerror("推播設定", "請貼上 Discord Webhook 網址。", parent=self)
            return
        if not self._store_secret():
            return
        target = self.orig if not self.is_new else self.t
        target["name"] = name
        target["enabled"] = bool(self.on_var.get())
        if self.t["kind"] == "telegram":
            target["chat_id"] = self.chat_var.get().strip()
        self.owner._apply_edit(target, self.is_new)
        self.destroy()


def open_dialog(parent):
    return SettingsDialog(parent)


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    d = open_dialog(root)
    d.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
