from __future__ import annotations

from datetime import datetime

from app.models import Event
from app.services.llm_client import LLMClient


class LLMRequiredError(RuntimeError):
    pass


class StrategyService:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def recommend(self, events: list[Event]) -> str:
        if not events:
            return "当前没有待处理的截止日期，保持当前节奏即可。"

        prompt = (
            "You are a deadline execution strategist. "
            "Return JSON only: {\"advice\":\"...\"}. "
            "Write concise Chinese advice with: prioritization, time allocation, risk warning."
        )
        serialized = [
            {
                "title": e.title,
                "group": e.group_name,
                "due_at": e.due_at.isoformat(timespec="minutes"),
                "priority": e.priority,
            }
            for e in events[:14]
        ]
        user = f"now={datetime.now().isoformat(timespec='minutes')}\nevents={serialized}"
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(f"生成规划建议失败：{self.llm.last_error or '未知错误'}")

        text = str(data.get("advice", "")).strip()
        if not text:
            raise LLMRequiredError("生成规划建议失败：AI 未返回有效内容")
        return text
