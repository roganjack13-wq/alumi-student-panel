# -*- coding: utf-8 -*-
"""
口語條件 → 選股策略檔（用使用者自己電腦上的 Claude Code：`claude -p`，走自己的訂閱）。

流程：組提示詞 → claude -p（不給任何工具、不存對話）→ 取出程式碼 → 安全檢查（AST 白名單）
      → 用幾檔模擬資料試跑 → 寫進 策略/<策略名>.py（TITLE／NL／LOGIC 三個欄位照舊）。
策略只是「篩選條件」：沒有下單、沒有讀寫檔、沒有連網；檢查不過就不存檔。
"""
import ast
import os
import re
import shutil
import subprocess

from strategy_store import STRAT_DIR, ensure_dir, safe_filename

NOWIN = 0x08000000
TIMEOUT = 180
MODEL = os.environ.get("ALUMI_STRAT_MODEL", "sonnet")

ALLOWED_IMPORTS = {"math", "statistics", "strategy_runtime"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "input",
                "getattr", "setattr", "delattr", "breakpoint", "exit", "quit", "help", "memoryview"}
ALLOWED_RUNTIME = {"BaseStrategy", "closes", "ma", "ema", "to_weekly", "to_monthly", "kd", "rsi", "macd",
                   "cross_up", "cross_down"}

SYSTEM = """你是台股選股策略的程式產生器。只輸出一個 ```python 程式碼區塊，不要任何說明文字。

程式碼規格（一定要遵守）：
- 第一行之後依序是三個字串常數：TITLE（策略名）、NL（使用者原話）、LOGIC（用繁體中文一兩句話寫清楚實際篩選邏輯，含參數，例如「週 KD(9) 的 K 值低於 20，且本週 K 由下往上穿越 D」）。
- 只能 import：math、statistics，以及 `from strategy_runtime import ...`。
- strategy_runtime 可用：BaseStrategy, closes(bars), ma(values,n), ema(values,n), to_weekly(bars), to_monthly(bars),
  kd(bars,n=9)->(K,D), rsi(values,n=14), macd(values,12,26,9)->(dif,signal,hist), cross_up(a,b,i=-1), cross_down(a,b,i=-1)。
  ma／rsi 的前幾筆是 None；cross_up/cross_down 的 b 可以是 list 或數字。
- 定義 class Strategy(BaseStrategy)，name = TITLE，bars_needed = 需要的日 K 根數，依最長期數計算並留餘裕：
  日線＝最長期數＋40（至少 60）；週線＝最長週數×5＋40（至少 260）；月線＝最長月數×21＋60。上限 1000（資料庫只有約 1000 個交易日＝約 200 週＝約 48 個月），超過就設 1000，
  而且 LOGIC 開頭要加「⚠ 資料不足：本機只有約 48 個月日 K，XX 算不出來，一定選不到。」並建議改用較短期數或改週線。
  filter_symbol 裡「資料不足」的門檻要用轉換後的週／月 K 根數判斷（例如月線 60MA 要至少 61 根月 K），不要另外寫死日 K 根數。
- 實作 filter_symbol(self, symbol, bars) -> bool。bars 是日 K list（由舊到新），每筆 dict：time(YYYY-MM-DD), open, high, low, close, volume（張）。
- 資料不夠時回 False；不要 print、不要讀寫檔、不要連網、不要用 getattr/eval/exec/open。
- 「黃金交叉」= K 由下往上穿越 D（或短均穿越長均，依語意）；「低檔」沒說數字時用 20；沒說期數用台灣常用預設（KD 9、RSI 14、MACD 12/26/9）。
- 條件看「最新一根」（最新一週／最新一天）是否成立。"""


class StrategyGenError(Exception):
    pass


def _claude_exe():
    """找 Claude Code 的 claude.exe（直接跑 exe，不經 .cmd，避免多行參數被截斷）。
    在 Claude 桌面版裡用 npm 裝的，會被 MSIX 虛擬化到 %LOCALAPPDATA%\\Packages\\Claude_*\\LocalCache\\Roaming\\npm，
    從桌面直接開的面板看不到 %APPDATA%\\npm，所以那裡也要找。可用環境變數 ALUMI_CLAUDE_EXE 指定。"""
    import glob
    sub = os.path.join("node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe")
    cands = [os.environ.get("ALUMI_CLAUDE_EXE") or ""]
    for found in (shutil.which("claude.exe"), shutil.which("claude")):
        if found:
            cands += [found, os.path.join(os.path.dirname(found), sub)]
    cands += [os.path.join(os.path.expandvars("%APPDATA%"), "npm", sub),
              os.path.expanduser(os.path.join("~", ".local", "bin", "claude.exe"))]
    cands += sorted(glob.glob(os.path.join(os.path.expandvars("%LOCALAPPDATA%"), "Packages", "Claude_*",
                                           "LocalCache", "Roaming", "npm", sub)))
    for c in cands:
        if c and c.lower().endswith(".exe") and os.path.isfile(c):
            return c
    raise StrategyGenError("找不到 claude.exe（Claude Code）。請先安裝並登入：npm i -g @anthropic-ai/claude-code，"
                           "再執行一次 claude 登入；或設環境變數 ALUMI_CLAUDE_EXE 指到 claude.exe")


def _ask_claude(prompt):
    # 規格放進 stdin：Windows 的 claude.cmd 會把多行命令列參數截斷（--system-prompt 只剩第一行）
    return run_claude(SYSTEM + "\n\n---\n\n" + prompt)


def run_claude(prompt, timeout=TIMEOUT, model=MODEL):
    """共用：把整段 prompt 經 stdin 交給本機 claude -p（不給工具、不存對話），回傳文字。研究室也用這個。"""
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("CLAUDECODE") or k.startswith("CLAUDE_CODE_") or k in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
            env.pop(k, None)
    cmd = [_claude_exe(), "-p", "--model", model, "--output-format", "text", "--tools", "",
           "--no-session-persistence", "--strict-mcp-config"]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=env, cwd=STRAT_DIR, creationflags=NOWIN)
    except subprocess.TimeoutExpired:
        raise StrategyGenError("Claude 超過 %d 秒沒有回應，請再按一次" % timeout)
    out = (r.stdout or "").strip()
    if r.returncode != 0 or not out:
        tail = ((r.stderr or "") + out).strip().splitlines()[-1:] or ["沒有輸出"]
        raise StrategyGenError("Claude 執行失敗：%s" % tail[0][:200])
    return out


def _extract_code(text):
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    code = (m.group(1) if m else text).strip()
    if "class Strategy" not in code:
        raise StrategyGenError("Claude 回覆裡沒有策略程式（class Strategy），請把條件寫具體一點再試")
    return code + "\n"


def check_code(code):
    """AST 白名單：只允許純計算。違規丟 StrategyGenError。"""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise StrategyGenError("產生的程式有語法錯誤：%s" % exc)
    has_cls = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS - {"strategy_runtime"}:
                    raise StrategyGenError("策略不能 import %s" % a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module not in ALLOWED_IMPORTS or node.level:
                raise StrategyGenError("策略不能 import %s" % node.module)
            if node.module == "strategy_runtime":
                bad = [a.name for a in node.names if a.name not in ALLOWED_RUNTIME]
                if bad:
                    raise StrategyGenError("strategy_runtime 沒有 %s" % ", ".join(bad))
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            raise StrategyGenError("策略不能使用 %s" % node.id)
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise StrategyGenError("策略不能使用 %s" % node.attr)
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await)):
            raise StrategyGenError("策略程式含不允許的語法")
        elif isinstance(node, ast.ClassDef) and node.name == "Strategy":
            has_cls = True
    if not has_cls:
        raise StrategyGenError("產生的程式沒有 class Strategy")
    return tree


def _meta(tree):
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            out[node.targets[0].id] = node.value.value
    return out


def _dry_run(code):
    """用模擬日 K 試跑兩檔，確認不會丟例外、回傳是布林。"""
    import random
    ns = {"__name__": "student_strategy_check"}
    exec(compile(code, "<strategy>", "exec"), ns)  # noqa: S102  已通過 AST 白名單
    strat = ns["Strategy"]()
    for seed in (1, 2):
        rng, px, bars = random.Random(seed), 100.0, []
        import datetime as dt
        d = dt.date(2023, 1, 2)
        while len(bars) < max(60, int(getattr(strat, "bars_needed", 60) or 60)):
            if d.weekday() < 5:
                o = px
                px = max(1.0, px * (1 + rng.uniform(-0.04, 0.04)))
                bars.append(dict(time=d.isoformat(), open=o, high=max(o, px) * 1.01, low=min(o, px) * 0.99,
                                 close=px, volume=rng.randint(100, 9000)))
            d += dt.timedelta(days=1)
        r = strat.filter_symbol("TEST", bars)
        if not isinstance(r, (bool, int)) and r is not None:
            raise StrategyGenError("filter_symbol 回傳的不是 True／False")
        strat.filter_symbol("TEST", bars[:5])        # 資料很少也不能出錯


def _prompt(nl, title, base_src=None):
    if base_src:
        return ("這是目前的策略檔：\n```python\n%s\n```\n\n請依照這個修改需求改寫整個檔案（TITLE 保持「%s」，"
                "NL 改成「原條件＋修改需求」，LOGIC 更新成修改後的邏輯）：\n%s" % (base_src, title, nl))
    return "策略名（TITLE）：%s\n使用者的口語選股條件（NL）：%s" % (title, nl)


def generate(nl, title, base_path=None):
    """產生（或修正 base_path 的）策略檔，回傳 (存檔路徑, LOGIC)。失敗丟 StrategyGenError。"""
    nl = (nl or "").strip()
    if not nl:
        raise StrategyGenError("請先在口語條件輸入選股條件")
    base_src = None
    if base_path:
        with open(base_path, "r", encoding="utf-8") as fh:
            base_src = fh.read()
    code = _extract_code(_ask_claude(_prompt(nl, title, base_src)))
    tree = check_code(code)
    try:
        _dry_run(code)
    except StrategyGenError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise StrategyGenError("產生的策略試跑出錯：%s: %s" % (type(exc).__name__, exc))
    meta = _meta(tree)
    ensure_dir()
    path = base_path or os.path.join(STRAT_DIR, safe_filename(meta.get("TITLE") or title))
    if not code.startswith("# -*- coding"):
        code = "# -*- coding: utf-8 -*-\n# 由「策略生成」用 Claude 產生；可以直接手改\n" + code
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(code)
    return path, meta.get("LOGIC") or meta.get("NL") or ""
