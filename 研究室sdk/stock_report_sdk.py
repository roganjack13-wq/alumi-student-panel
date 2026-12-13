# -*- coding: utf-8 -*-
"""
個股研究報告 SDK（學員版骨架）。
- 保留八大報告分頁介面外皮
- 不包含任何課程私有研究 Skill 內容與外部真實資料爬蟲
"""
from .llm_client import LLMClient

REPORT_SECTIONS = (
    ("摘要", "summary"),
    ("法人", "inst"),
    ("財報", "finance"),
    ("籌碼", "chip"),
    ("市場熱點", "hot"),
    ("產業", "industry"),
    ("研究報告", "research"),
    ("技術型態", "tech"),
)


class StockReportSDK:
    """研究報告產生器骨架：資料收集 -> Prompt 組裝 -> LLM 產生 -> 格式化輸出。"""

    def __init__(self, llm_client=None):
        self.llm = llm_client or LLMClient()

    def collect_facts(self, symbol: str) -> dict:
        """
        TODO: 學員請在此串接自己的行情／財報／籌碼資料來源。
        """
        return {
            "symbol": symbol,
            "note": "此處為教學骨架模擬事實資料（未接真實資料通道）。",
        }

    def build_prompt(self, symbol: str, section_key: str, facts: dict) -> tuple:
        """
        TODO: 學員請在此撰寫屬於自己的分析 Prompt 模板（學員版不含封裝 Skill）。
        """
        system_prompt = f"你是一位專業投資研究助理，請針對 {section_key} 面向進行客觀整理。"
        user_prompt = f"標的：{symbol}\n可用事實資料：{facts}"
        return system_prompt, user_prompt

    def generate_report(self, symbol: str, section_key: str = "summary") -> str:
        facts = self.collect_facts(symbol)
        sys_p, usr_p = self.build_prompt(symbol, section_key, facts)
        llm_out = self.llm.complete(sys_p, usr_p)
        section_label = next((lbl for lbl, k in REPORT_SECTIONS if k == section_key), section_key)
        return (
            f"=== {symbol}｜{section_label}（學員版報告骨架） ===\n\n"
            f"{llm_out}\n\n"
            "----------------------------------------\n"
            "實作提示：\n"
            "1. 在 StockReportSDK.collect_facts() 串接您的資料源\n"
            "2. 在 StockReportSDK.build_prompt() 設計您的分析邏輯\n"
            "3. 在 LLMClient.complete() 填入您的 API 呼叫"
        )
