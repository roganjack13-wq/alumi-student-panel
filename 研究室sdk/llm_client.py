# -*- coding: utf-8 -*-
"""
LLM 客戶端骨架（學員版）。
請勿將真實 API Key 寫死於程式碼或提交至版本控制中；請改由環境變數或本地未追蹤的設定檔讀取。
"""
import json
import os


class LLMClient:
    """抽象 LLM 呼叫介面骨架。"""

    def __init__(self, config_path: str = ""):
        self.api_key = os.environ.get("LLM_API_KEY", "")
        self.model = "gemini-2.5-flash"
        if config_path and os.path.isfile(config_path):
            with open(config_path, "r", encoding="utf-8") as fh:
                cfg = json.load(fh)
            self.api_key = cfg.get("api_key", self.api_key)
            self.model = cfg.get("model", self.model)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """
        TODO: 學員請在此串接自己選用的 LLM SDK（例如 google-genai 或 openai）。
        """
        return (
            "【LLM 骨架模擬回應】\n"
            f"- 模型：{self.model}\n"
            f"- 系統提示詞長度：{len(system_prompt)} 字元\n"
            f"- 使用者提示詞：{user_prompt[:120]}...\n"
            "→ 請於 LLMClient.complete() 實作真實模型呼叫。"
        )
