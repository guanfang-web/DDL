from __future__ import annotations

import re
from datetime import datetime

from app.models import Event
from app.services.llm_client import LLMClient


class LLMRequiredError(RuntimeError):
    pass


class GroupingService:
    _BANNED = {
        "general",
        "misc",
        "other",
        "default",
        "uncategorized",
        "unknown",
    }
    _YEAR_RE = re.compile(r"\b(20\d{2})\b")
    _STAGE_TERMS = (
        "notification",
        "deadline",
        "submission",
        "submit",
        "abstract",
        "camera-ready",
        "camera ready",
        "rebuttal",
        "phase",
        "round",
        "start",
        "opening",
        "close",
        "milestone",
        "kickoff",
    )

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def infer_group(
        self,
        event_title: str,
        event_description: str,
        existing_groups: list[str],
        due_at: datetime | None = None,
    ) -> str:
        prompt = (
            "You classify ONE deadline event into a parent group by ENTITY. "
            "Return JSON only: {\"group_name\":\"...\"}. "
            "Entity merge policy: merge all milestones that belong to the same concrete entity "
            "(same conference edition or same conference when edition unknown, same project, same grant, "
            "same product/release line, same course). "
            "Do NOT split by stage words like submission/notification/camera-ready/phase. "
            "Do NOT merge across different entities even if topic is similar. "
            "Prefer reusing an existing_groups name when it is the same entity. "
            "Year rule: never hallucinate a year. Include year only if supported by title/description or due_at. "
            "No generic buckets. Max 40 chars."
        )
        user = (
            f"title: {event_title}\n"
            f"description: {event_description}\n"
            f"due_at: {due_at.isoformat(timespec='minutes') if due_at else 'unknown'}\n"
            f"existing_groups: {existing_groups[:400]}"
        )
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(
                f"LLM group classification failed: {self.llm.last_error or 'unknown error'}"
            )

        name = self._normalize_group_name(str(data.get("group_name", "")).strip())
        issue = self._group_name_issue(name, event_title, event_description, due_at)
        if issue:
            repaired = self._repair_group_name(
                event_title=event_title,
                event_description=event_description,
                due_at=due_at,
                existing_groups=existing_groups,
                previous_name=name,
                issue=issue,
            )
            name = self._normalize_group_name(repaired)
            issue2 = self._group_name_issue(name, event_title, event_description, due_at)
            if issue2:
                raise LLMRequiredError(f"LLM group classification invalid after repair: {issue2}")
        return name[:40]

    def reclassify_batch(self, events: list[Event], existing_groups: list[str]) -> dict[int, str]:
        if not events:
            return {}
        prompt = (
            "You reclassify deadline events into dynamic parent groups by ENTITY. "
            "Return JSON only: {\"assignments\":[{\"id\":1,\"group_name\":\"...\"}]}. "
            "Merge events that belong to the same concrete entity "
            "(same conference edition or same conference when edition unknown, same project, same grant, "
            "same course, same product line). "
            "Do NOT split by milestone words (submission/notification/rebuttal/camera-ready/phase). "
            "Do NOT merge different entities only because of topic similarity. "
            "Prefer reusing existing_groups names for same entity. "
            "Year rule: never hallucinate a year. Include year only if supported by title/description/due_at. "
            "Use specific names only (no general/misc/other/default)."
        )
        payload = [
            {
                "id": e.id,
                "title": e.title,
                "description": e.description,
                "current_group": e.group_name,
                "due_at": e.due_at.isoformat(timespec="minutes"),
            }
            for e in events
        ]
        user = f"events={payload}\nexisting_groups={existing_groups[:600]}"
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(f"LLM batch reclassify failed: {self.llm.last_error or 'unknown error'}")

        rows = data.get("assignments")
        if not isinstance(rows, list):
            raise LLMRequiredError("LLM batch reclassify failed: assignments missing")

        by_id = {e.id: e for e in events}
        result = self._parse_batch_assignments(rows, by_id)
        issues = self._collect_batch_issues(result, by_id)
        if issues:
            repaired_rows = self._repair_batch_assignments(
                events=events,
                existing_groups=existing_groups,
                previous_assignments=result,
                issues=issues,
            )
            result = self._parse_batch_assignments(repaired_rows, by_id)
            issues = self._collect_batch_issues(result, by_id)
            if issues:
                joined = "; ".join(issues[:3])
                raise LLMRequiredError(f"LLM batch reclassify invalid after repair: {joined}")
        return result

    def simplify_event_name(self, event_title: str, event_description: str = "") -> str:
        prompt = (
            "Generate a short filesystem-safe slug for a deadline task. "
            "Return JSON only: {\"slug\":\"...\"}. "
            "Rules: 2-6 words, letters/numbers/hyphen only, lowercase."
        )
        user = f"title: {event_title}\ndescription: {event_description}"
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(f"LLM slug generation failed: {self.llm.last_error or 'unknown error'}")

        raw = str(data.get("slug", "")).strip().lower()
        if not raw:
            raise LLMRequiredError("LLM slug generation failed: empty slug")

        safe = re.sub(r"[^a-z0-9\-]+", "-", raw).strip("-")
        safe = re.sub(r"-{2,}", "-", safe)
        if not safe:
            raise LLMRequiredError("LLM slug generation failed: invalid slug characters")
        return safe[:48]

    def _parse_batch_assignments(self, rows: list[dict], by_id: dict[int, Event]) -> dict[int, str]:
        result: dict[int, str] = {}
        valid_ids = set(by_id.keys())
        for row in rows:
            if not isinstance(row, dict):
                continue
            rid = row.get("id")
            if not isinstance(rid, int) or rid not in valid_ids:
                continue
            name = self._normalize_group_name(str(row.get("group_name", "")).strip())
            if not name:
                continue
            result[rid] = name[:40]
        return result

    def _collect_batch_issues(self, assignments: dict[int, str], by_id: dict[int, Event]) -> list[str]:
        issues: list[str] = []
        for rid, name in assignments.items():
            event = by_id.get(rid)
            if not event:
                continue
            issue = self._group_name_issue(name, event.title, event.description, event.due_at)
            if issue:
                issues.append(f"id={rid} {issue}")
        return issues

    def _repair_batch_assignments(
        self,
        events: list[Event],
        existing_groups: list[str],
        previous_assignments: dict[int, str],
        issues: list[str],
    ) -> list[dict]:
        prompt = (
            "Fix invalid entity-group assignments. "
            "Return JSON only: {\"assignments\":[{\"id\":1,\"group_name\":\"...\"}]}. "
            "Keep grouping by the same ENTITY, not by milestone stage. "
            "Do not hallucinate year. No generic buckets."
        )
        payload = [
            {
                "id": e.id,
                "title": e.title,
                "description": e.description,
                "current_group": e.group_name,
                "due_at": e.due_at.isoformat(timespec="minutes"),
            }
            for e in events
        ]
        user = (
            f"events={payload}\n"
            f"existing_groups={existing_groups[:600]}\n"
            f"previous_assignments={previous_assignments}\n"
            f"invalid_reasons={issues[:12]}"
        )
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(f"LLM batch reclassify repair failed: {self.llm.last_error or 'unknown error'}")
        rows = data.get("assignments")
        if not isinstance(rows, list):
            raise LLMRequiredError("LLM batch reclassify repair failed: assignments missing")
        return rows

    def _repair_group_name(
        self,
        event_title: str,
        event_description: str,
        due_at: datetime | None,
        existing_groups: list[str],
        previous_name: str,
        issue: str,
    ) -> str:
        prompt = (
            "Repair invalid group_name for entity-based grouping. "
            "Return JSON only: {\"group_name\":\"...\"}. "
            "Use the same ENTITY, remove milestone words, do not hallucinate year, no generic buckets."
        )
        user = (
            f"title: {event_title}\n"
            f"description: {event_description}\n"
            f"due_at: {due_at.isoformat(timespec='minutes') if due_at else 'unknown'}\n"
            f"existing_groups: {existing_groups[:400]}\n"
            f"previous_group_name: {previous_name}\n"
            f"invalid_reason: {issue}"
        )
        data = self.llm.chat_json(prompt, user)
        if not data:
            raise LLMRequiredError(f"LLM group repair failed: {self.llm.last_error or 'unknown error'}")
        name = str(data.get("group_name", "")).strip()
        if not name:
            raise LLMRequiredError("LLM group repair failed: empty group_name")
        return name

    def _group_name_issue(
        self,
        name: str,
        event_title: str,
        event_description: str,
        due_at: datetime | None,
    ) -> str | None:
        if not name:
            return "empty group_name"
        if name.lower() in self._BANNED:
            return f"generic label: {name}"
        if self._contains_stage_term(name):
            return f"group_name contains stage terms: {name}"
        if self._has_year_conflict(name, event_title, event_description, due_at):
            return f"group_name has unsupported year: {name}"
        return None

    def _contains_stage_term(self, name: str) -> bool:
        lower = name.lower()
        return any(term in lower for term in self._STAGE_TERMS)

    def _has_year_conflict(
        self,
        name: str,
        event_title: str,
        event_description: str,
        due_at: datetime | None,
    ) -> bool:
        name_years = set(self._YEAR_RE.findall(name))
        if not name_years:
            return False
        source_years = set(self._YEAR_RE.findall(f"{event_title} {event_description}"))
        if due_at is not None:
            source_years.add(str(due_at.year))
        if not source_years:
            return True
        return not name_years.issubset(source_years)

    @staticmethod
    def _normalize_group_name(text: str) -> str:
        text = re.sub(r"\s+", " ", text).strip()
        text = text.strip("-_")
        return text
