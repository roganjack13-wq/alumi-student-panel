# -*- coding: utf-8 -*-
"""學員版策略清單：列出 策略/*.py，不含 LLM 產出流程。"""
import ast
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
STRAT_DIR = os.path.join(HERE, "策略")
_META_NAMES = frozenset(("TITLE", "NL", "LOGIC"))


def ensure_dir():
    if not os.path.isdir(STRAT_DIR):
        os.makedirs(STRAT_DIR)


def list_strategies():
    ensure_dir()
    out = []
    for name in sorted(os.listdir(STRAT_DIR)):
        if not name.endswith(".py") or name.startswith("_") or name.startswith("沙盒"):
            continue
        path = os.path.join(STRAT_DIR, name)
        meta = read_meta(path)
        meta["path"] = path
        meta["file"] = name
        out.append(meta)
    return out


def read_meta(path):
    title = os.path.splitext(os.path.basename(path))[0]
    nl = ""
    logic = ""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
        tree = ast.parse(src)
        for node in tree.body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            t = node.targets[0]
            if not isinstance(t, ast.Name) or t.id not in _META_NAMES:
                continue
            val = node.value
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                if t.id == "TITLE":
                    title = val.value
                elif t.id == "NL":
                    nl = val.value
                elif t.id == "LOGIC":
                    logic = val.value
    except (OSError, SyntaxError, ValueError):
        pass
    return {"title": title, "nl": nl, "logic": logic}


def safe_filename(title):
    title = re.sub(r'[<>:"/\\\\|?*]', "", str(title or "").strip()) or "未命名策略"
    title = title.replace(" ", "")
    if not title.endswith(".py"):
        title = title + ".py"
    return title


def save_placeholder(title, nl="", logic=""):
    """學員自行新增空策略檔（不呼叫 LLM）。"""
    ensure_dir()
    name = safe_filename(title)
    path = os.path.join(STRAT_DIR, name)
    body = (
        "# -*- coding: utf-8 -*-\n"
        "TITLE = %r\n"
        "NL = %r\n"
        "LOGIC = %r\n\n"
        "from strategy_runtime import BaseStrategy\n\n"
        "class Strategy(BaseStrategy):\n"
        "    name = TITLE\n"
        "    def filter_symbol(self, symbol, bars):\n"
        "        return len(bars) >= 5\n"
    ) % (title, nl, logic)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path
