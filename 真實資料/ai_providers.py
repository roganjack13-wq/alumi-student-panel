# -*- coding: utf-8 -*-
"""
研究室可選的 AI 來源：Claude／ChatGPT／Gemini。

  Claude  ：本機 claude.exe（使用者自己的訂閱，strategy_llm.run_claude）
  ChatGPT ：有設定 OpenAI API Key → 直接呼叫 API；沒有 → 本機 Codex CLI（ChatGPT 帳號登入）
  Gemini  ：有設定 Gemini API Key → 直接呼叫 API；沒有 → 本機 gemini CLI（有裝才用）

API Key 只由使用者在研究室「⚙ AI 設定」視窗自己輸入，存在 Windows 認證管理員（服務名 alumi-ai），
讀取與呼叫都交給系統 Python 跑 ai_helper.py；面板程式本身拿不到金鑰，任何訊息也不會印出金鑰。
選擇與模型名稱（不含機密）存 ai_settings.json。
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
STRAT = os.path.join(os.path.dirname(HERE), "選股策略")
if STRAT not in sys.path:
    sys.path.insert(0, STRAT)
SETTINGS = os.path.join(HERE, "ai_settings.json")
HELPER = os.path.join(HERE, "ai_helper.py")
NOWIN = 0x08000000 if os.name == "nt" else 0

PROVIDERS = [("claude", "Claude"), ("chatgpt", "ChatGPT"), ("gemini", "Gemini")]
LABEL = dict(PROVIDERS)
DEFAULTS = {"provider": "claude", "openai_model": "gpt-5-mini", "gemini_model": "gemini-flash-latest",
            "codex_model": ""}


class AIError(RuntimeError):
    pass


# ---------------------------------------------------------------- 設定（不含機密）
def load_settings():
    d = dict(DEFAULTS)
    try:
        with open(SETTINGS, encoding="utf-8") as fh:
            d.update({k: v for k, v in json.load(fh).items() if k in DEFAULTS})
    except Exception:  # noqa: BLE001
        pass
    return d


def save_settings(**kw):
    d = load_settings()
    d.update({k: v for k, v in kw.items() if k in DEFAULTS})
    with open(SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    return d


# ---------------------------------------------------------------- 系統 Python 小幫手
def _sys_python():
    try:
        import real_data
        py = real_data.CFG.get("skcom_python")
    except Exception:  # noqa: BLE001
        py = None
    return py if py and os.path.isfile(py) else None


def helper(op, timeout=60, **kw):
    py = _sys_python()
    if not py:
        return {"ok": False, "msg": "找不到系統 Python（設定檔 skcom_python）"}
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    for k in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    payload = json.dumps(dict(kw, op=op), ensure_ascii=False) + "\n"
    try:
        r = subprocess.run([py, "-X", "utf8", HELPER], input=payload, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, creationflags=NOWIN)
    except subprocess.TimeoutExpired:
        return {"ok": False, "msg": "AI 連線超過 %d 秒沒有回應" % timeout}
    lines = (r.stdout or "").strip().splitlines()
    try:
        return json.loads(lines[-1])
    except Exception:  # noqa: BLE001
        err = (r.stderr or "").strip().splitlines()
        return {"ok": False, "msg": "小幫手沒有回應（%s）" % (err[-1][:120] if err else "無訊息")}


def has_keys():
    r = helper("has_secret", 30, keys=["openai", "gemini"])
    return r.get("has", {}) if r.get("ok") else {}


def set_key(name, value):
    return helper("set_secret", 30, key=name, value=value)


# ---------------------------------------------------------------- 本機 CLI
def _clean_env():
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("CLAUDECODE") or k.startswith("CLAUDE_CODE_") or k in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
            env.pop(k, None)
    return env


def codex_exe():
    cands = [os.environ.get("ALUMI_CODEX_EXE", ""), shutil.which("codex") or ""]
    appdata = os.environ.get("APPDATA", "")
    cands += [os.path.join(appdata, "npm", "codex.cmd")]
    cands += glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages", "Claude_*", "LocalCache",
                                    "Roaming", "npm", "codex.cmd"))
    cands += [os.path.join(os.path.expanduser("~"), ".codex", ".sandbox-bin", "codex.exe")]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


def gemini_exe():
    cands = [os.environ.get("ALUMI_GEMINI_EXE", ""), shutil.which("gemini") or "",
             os.path.join(os.environ.get("APPDATA", ""), "npm", "gemini.cmd")]
    cands += glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages", "Claude_*", "LocalCache",
                                    "Roaming", "npm", "gemini.cmd"))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


def _run_codex(prompt, model, timeout):
    exe = codex_exe()
    if not exe:
        raise AIError("沒有設定 OpenAI API Key，電腦上也找不到 Codex CLI；請到「⚙ AI 設定」填 API Key")
    fd, out = tempfile.mkstemp(suffix=".txt")
    os.close(fd)
    cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "-o", out]
    if model:
        cmd += ["-m", model]
    cmd.append("-")
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=_clean_env(), cwd=tempfile.gettempdir(), creationflags=NOWIN)
        with open(out, encoding="utf-8", errors="replace") as fh:
            text = fh.read().strip()
    except subprocess.TimeoutExpired:
        raise AIError("ChatGPT（Codex）超過 %d 秒沒有回應" % timeout)
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
    if not text:
        lines = [x for x in ((r.stderr or "") + (r.stdout or "")).splitlines() if "ERROR" in x or "error" in x]
        msg = lines[-1][:200] if lines else "沒有輸出"
        if "model_not_found" in msg or "not supported" in msg:
            msg = "Codex CLI 版本太舊或模型不支援，請更新 Codex，或改填 OpenAI API Key"
        raise AIError("ChatGPT（Codex）執行失敗：%s" % msg)
    return text


def _run_gemini_cli(prompt, timeout):
    exe = gemini_exe()
    if not exe:
        raise AIError("沒有設定 Gemini API Key，電腦上也找不到 gemini CLI；請到「⚙ AI 設定」填 API Key")
    try:
        r = subprocess.run([exe, "-p", "請依照 stdin 的指示回答"], input=prompt, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=_clean_env(),
                           cwd=tempfile.gettempdir(), creationflags=NOWIN)
    except subprocess.TimeoutExpired:
        raise AIError("Gemini 超過 %d 秒沒有回應" % timeout)
    out = (r.stdout or "").strip()
    if r.returncode != 0 or not out:
        tail = ((r.stderr or "") + out).strip().splitlines()[-1:] or ["沒有輸出"]
        raise AIError("Gemini CLI 執行失敗：%s" % tail[0][:200])
    return out


# ---------------------------------------------------------------- 對外
def run_ai(provider, prompt, timeout=240):
    """provider：claude／chatgpt／gemini → 回覆文字；失敗丟 AIError（訊息不含金鑰）。"""
    st = load_settings()
    provider = provider or st["provider"]
    if provider == "claude":
        import strategy_llm
        try:
            return strategy_llm.run_claude(prompt, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            raise AIError(str(exc))
    if provider in ("chatgpt", "gemini"):
        name = "openai" if provider == "chatgpt" else "gemini"
        if has_keys().get(name):
            model = st["openai_model" if name == "openai" else "gemini_model"]
            r = helper("ask", timeout + 10, provider=name, model=model, prompt=prompt, timeout=timeout)
            if not r.get("ok"):
                raise AIError(r.get("msg", "%s 呼叫失敗" % LABEL[provider]))
            return r["text"]
        if provider == "chatgpt":
            return _run_codex(prompt, st.get("codex_model", ""), timeout)
        return _run_gemini_cli(prompt, timeout)
    raise AIError("不支援的 AI 來源：%s" % provider)
