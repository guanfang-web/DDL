from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional


@dataclass
class EventGroup:
    id: int
    name: str
    summary: str


@dataclass
class Event:
    id: int
    title: str
    description: str
    due_at: datetime
    status: str
    priority: int
    group_id: Optional[int]
    group_name: str
    folder_path: Optional[str]


@dataclass
class ReviewEntry:
    id: int
    review_date: date
    status_color: str
    done_today: str
    plan_tomorrow: str
    ideas: str
    summary_line: str
    llm_summarized_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


@dataclass
class LicenseRuntimeState:
    status: str
    edition: str
    message: str
    expires_at: Optional[datetime]
    days_left: Optional[int]
    is_activated: bool
    is_writable: bool
    feature_flags: set[str]


@dataclass
class LicenseActivationResult:
    ok: bool
    message: str
    runtime: LicenseRuntimeState
