# -*- coding: utf-8 -*-
"""學員版骨架沙盒：掃描規格 + 走完 demo 流程。失敗即以非 0 結束。"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(ROOT, "前端版面")
LOGIN = os.path.join(ROOT, "登入連接頁")
BAT = os.path.join(ROOT, "登入連接.bat")
STEPS = []


def record(name, ok, detail=""):
    STEPS.append((name, bool(ok), detail))
    mark = "PASS" if ok else "FAIL"
    print("[%s] %s%s" % (mark, name, (" — " + detail) if detail else ""))


def walk_files():
    out = []
    skip_dir = {".git", "__pycache__", ".venv", "node_modules"}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in skip_dir]
        for fn in filenames:
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, ROOT)
            out.append((path, rel, fn.lower()))
    return out


def read_text(path):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        return "", str(exc)
    for enc in ("utf-8", "utf-8-sig", "cp950"):
        try:
            return raw.decode(enc), None
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), None


def scan_specs(files):
    forbidden_dirs = []
    private_hits = []
    kgi_hits = []
    password_hits = []
    skill_hits = []
    private_re = re.compile(
        r"(github\.com|origin\.cursor\.com|Anddo1111|C:\\\\Users\\\\anton|"
        r"C:\\Users\\anton|onedrive\.live\.com|quoteapi\.kgi\.com|"
        r"kgi\.com\.tw|t\.me/|api\.telegram)",
        re.I,
    )
    hardcoded_pw_re = re.compile(
        r"(quote_pwd\s*=\s*['\"][^'\"]+['\"]|password\s*=\s*['\"][^'\"]{4,}['\"])",
        re.I,
    )
    allow_pw_files = {
        os.path.normpath(os.path.join(LOGIN, "login_connector.py")),
        os.path.normpath(os.path.join(ROOT, "sandbox", "run_demo.py")),
    }

    for path, rel, lower in files:
        parts = rel.replace("\\", "/").split("/")
        if "股票分析skill" in parts:
            forbidden_dirs.append(rel)
            skill_hits.append(rel)
        if lower.endswith((".md", ".py", ".json", ".txt", ".bat", ".example.json")):
            text, err = read_text(path)
            if err:
                continue
            if "股票分析skill" in text and "sandbox" not in rel.replace("\\", "/"):
                for m in re.finditer("股票分析skill", text):
                    window = text[max(0, m.start() - 80): m.end() + 80]
                    if re.search(r"不含|不納|不提供|不載入|已清除|不包含|not in", window):
                        continue
                    skill_hits.append(rel)
                    break
            is_checker = os.path.basename(path) == "run_demo.py"
            if not is_checker and private_re.search(text):
                private_hits.append(rel)
            if (not is_checker) and re.search(r"凱基證券|凯基证券|key\s*=\s*[\"']kgi[\"']", text) and "已排除" not in text and "已移除" not in text:
                kgi_hits.append(rel)
            if os.path.normpath(path) not in allow_pw_files and hardcoded_pw_re.search(text):
                if "YOUR_API_KEY_HERE" not in text:
                    password_hits.append(rel)

    jllm_hits = []
    key_hits = []
    for path, rel, lower in files:
        if not lower.endswith(".py"):
            continue
        if os.path.basename(path) == "run_demo.py":
            continue
        text, err = read_text(path)
        if err:
            continue
        if re.search(r"\bJLLM\b|from 研究室sdk.stock_report_sdk import SKILLS|import SKILLS", text):
            if "不提供" not in text and "不含" not in text:
                jllm_hits.append(rel)
        if re.search(r"TRADINGVIEW_API|tv_api_key|generativelanguage\.googleapis", text, re.I):
            key_hits.append(rel)

    record("規格：不含股票分析skill 目錄／檔案", not forbidden_dirs and not skill_hits, ", ".join(skill_hits[:5]))
    record("規格：不含私人連結", not private_hits, ", ".join(private_hits[:5]))
    record("規格：登入頁無凱基選項／連結", not kgi_hits, ", ".join(kgi_hits[:5]))
    record("規格：程式未寫死密碼", not password_hits, ", ".join(password_hits[:5]))
    record("規格：未串接官方 API key／TradingView key", not key_hits, ", ".join(key_hits[:5]))
    record("規格：未載入 JLLM／SKILLS 封裝", not jllm_hits, ", ".join(jllm_hits[:5]))


def scan_bat():
    text, err = read_text(BAT)
    ok = (not err) and "login_connector.py" in text and "C:\\Users\\" not in text and "kgi" not in text.lower()
    record("批次檔存在且用相對路徑啟動登入頁", ok, err or BAT)
    return ok


def run_py(args, cwd, timeout=40):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8"] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def run_step(name, args, cwd, timeout=40):
    try:
        proc = run_py(args, cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        record(name, False, "逾時")
        return False
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()
    ok = proc.returncode == 0
    tail = out.replace("\n", " | ")[-240:]
    record(name, ok, tail if ok else (tail or "exit %s" % proc.returncode))
    return ok


def main():
    os.chdir(ROOT)
    files = walk_files()
    record("學員版根目錄可讀", os.path.isdir(ROOT), ROOT)
    scan_specs(files)
    scan_bat()
    run_step("選股模板掃描", [os.path.join(ROOT, "選股策略", "策略模板", "範例策略_模板.py")], ROOT)
    run_step("Q2 圖表資料流 selftest（週K由日K合成）", [os.path.join(FRONT, "q2_chart.py")], FRONT)
    run_step("登入頁 selftest", [os.path.join(LOGIN, "login_connector.py"), "--selftest"], LOGIN)
    run_step("登入頁 sandbox-demo（帳號密碼欄＋四槽連線）", [os.path.join(LOGIN, "login_connector.py"), "--sandbox-demo"], LOGIN, timeout=60)
    run_step("戰情室 sandbox-demo（Q1/Q3 聯動 Q2）", [os.path.join(FRONT, "warroom_layout.py"), "--sandbox-demo"], FRONT)
    run_step("研究室 sandbox-demo", [os.path.join(FRONT, "open_lab_window.py"), "--view", "report", "--sandbox-demo"], FRONT)
    run_step("策略股池 sandbox-demo", [os.path.join(FRONT, "open_lab_window.py"), "--view", "pool", "--sandbox-demo"], FRONT)
    run_step("風控警示 sandbox-demo", [os.path.join(FRONT, "open_risk_window.py"), "--sandbox-demo"], FRONT)
    run_step("風控目錄 unittest", [os.path.join(FRONT, "open_risk_catalog_sandbox.py")], FRONT)
    run_step("風控行動訊號 unittest", [os.path.join(FRONT, "open_risk_signal_sandbox.py")], FRONT)

    failed = [name for name, ok, _ in STEPS if not ok]
    print("")
    print("合計 %d 步，失敗 %d 步" % (len(STEPS), len(failed)))
    if failed:
        print("失敗項目：" + "；".join(failed))
        return 1
    print("全部通過")
    return 0


if __name__ == "__main__":
    sys.exit(main())
