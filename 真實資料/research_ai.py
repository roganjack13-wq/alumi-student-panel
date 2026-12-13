# -*- coding: utf-8 -*-
"""
研究室「AI 解讀」：把 real_data.research() 八區的雪鴞數字一次交給使用者選的 AI（Claude／ChatGPT／Gemini，見 ai_providers），
每區寫 2～4 行繁中解讀。只根據給的數字描述現況，不給買賣建議、目標價、停損停利，不預測漲跌。
同一檔、同一份數字 30 分鐘內重問直接用快取。
"""
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STRAT = os.path.join(os.path.dirname(HERE), "選股策略")
if STRAT not in sys.path:
    sys.path.insert(0, STRAT)

LABELS = {"summary": "摘要", "inst": "法人", "finance": "財報", "chip": "籌碼", "hot": "市場熱點",
          "industry": "產業", "research": "研究報告", "tech": "技術型態"}
FOOTER = "（%s 依雪鴞數字整理，僅供研究參考，不構成投資建議）"
_cache = {}

RULES = """你是台股研究助理，替一位期貨營業員整理個股資料。下面是某檔股票八個區塊的原始數字（來源：雪鴞資料庫）。
請「只根據這些數字」為每個區塊寫 2～4 行繁體中文（台灣用語）解讀：重點是數字代表的現況、變化方向、彼此之間的關係與值得留意的地方。

嚴格規則：
- 不給任何買進／賣出／持有建議，不寫目標價、合理價、停損停利，不預測未來漲跌，不用「建議」「可以布局」「逢低買進」這類字眼。
- 不編造數字以外的事實（新聞、法說、產品）；數字沒有的就說「資料未提供」。
- 「研究報告」區：根據各區數字寫一段整體綜合觀察（3～4 行）。
- 某區原始數字是「沒有資料」或錯誤訊息，就回一句說明即可。

只輸出一個 JSON 物件，不要其他文字：
{"summary": "...", "inst": "...", "finance": "...", "chip": "...", "hot": "...", "industry": "...", "research": "...", "tech": "..."}"""


def footer(provider=None):
    import ai_providers
    return FOOTER % ai_providers.LABEL.get(provider or ai_providers.load_settings()["provider"], "AI")


def interpret(sym, sections, timeout=240, provider=None):
    """sections＝real_data.research(sym) 的結果 → {key: 解讀文字}。失敗丟例外（呼叫端顯示訊息）。
    provider：claude／chatgpt／gemini；不給就用 ai_settings.json 的選擇。"""
    import ai_providers
    provider = provider or ai_providers.load_settings()["provider"]
    body = "\n\n".join("【%s】(%s)\n%s" % (LABELS.get(k, k), k, sections.get(k, "")) for k in LABELS)
    key = hashlib.sha1((provider + sym + body).encode("utf-8")).hexdigest()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    text = ai_providers.run_ai(provider, "%s\n\n---\n股票：%s\n\n%s" % (RULES, sym, body), timeout=timeout)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("%s 回覆不是 JSON：%s" % (ai_providers.LABEL.get(provider, provider), text[:80]))
    data = json.loads(m.group(0))
    out = {k: str(data.get(k) or "").strip() for k in LABELS}
    _cache[key] = (time.time(), out)
    return out
