from __future__ import annotations

from datetime import datetime

from app.models import ReviewEntry
from app.services.llm_client import LLMClient


class LLMRequiredError(RuntimeError):
    pass


class ReviewService:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def build_summary_line(self, done_today: str, plan_tomorrow: str, ideas: str) -> str:
        done_head = self._first_meaningful_line(done_today)
        plan_head = self._first_meaningful_line(plan_tomorrow)
        ideas_head = self._first_meaningful_line(ideas)

        parts: list[str] = []
        if done_head:
            parts.append(f"完成 {done_head}")
        if plan_head:
            parts.append(f"明日 {plan_head}")
        if ideas_head:
            parts.append(f"想法 {ideas_head}")
        if not parts:
            return "这一天暂未填写有效内容。"
        text = "；".join(parts)
        return text[:88] + ("..." if len(text) > 88 else "")

    def summarize_entries(self, entries: list[ReviewEntry]) -> dict[int, str]:
        if not entries:
            return {}
        payload = [
            {
                "id": entry.id,
                "review_date": entry.review_date.isoformat(),
                "status_color": entry.status_color,
                "done_today": entry.done_today[:900],
                "plan_tomorrow": entry.plan_tomorrow[:900],
                "ideas": entry.ideas[:900],
                "current_summary": entry.summary_line,
            }
            for entry in entries
        ]
        prompt = (
            "You summarize daily review notes into concise, coherent Chinese one-liners. "
            "Return JSON only: {\"items\":[{\"id\":1,\"summary_line\":\"...\"}]}. "
            "Each summary_line must be one sentence, <= 45 Chinese chars, "
            "preserve continuity across adjacent days, and highlight the main progress or tension. "
            "Do not write markdown or bullet points."
        )
        user = (
            f"now={datetime.now().isoformat(timespec='minutes')}\n"
            f"entries={payload}"
        )
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(f"LLM review summarize failed: {self.llm.last_error or 'unknown error'}")

        items = data.get("items")
        if not isinstance(items, list):
            raise LLMRequiredError("LLM review summarize failed: items missing")

        result: dict[int, str] = {}
        valid_ids = {entry.id for entry in entries}
        for item in items:
            if not isinstance(item, dict):
                continue
            entry_id = item.get("id")
            if not isinstance(entry_id, int) or entry_id not in valid_ids:
                continue
            summary = str(item.get("summary_line", "")).strip()
            if not summary:
                continue
            result[entry_id] = summary[:80]
        if not result:
            raise LLMRequiredError("LLM review summarize failed: empty summaries")
        return result

    @staticmethod
    def _first_meaningful_line(text: str) -> str:
        for raw in text.splitlines():
            line = raw.strip().lstrip("-").lstrip("*").strip()
            if line:
                return line[:24]
        return ""
