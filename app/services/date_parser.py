from __future__ import annotations

from datetime import datetime


def parse_due_text(raw: str, now: datetime | None = None) -> datetime:
    text = raw.strip().replace("/", "-").replace(".", "-")
    if not text:
        raise ValueError("DDL is empty. Use yy-mm-dd-hh or dd-hh.")

    now = now or datetime.now()
    parts = [p for p in text.split("-") if p]
    if len(parts) not in {2, 3, 4}:
        raise ValueError("Invalid DDL format. Use yy-mm-dd-hh, mm-dd-hh, or dd-hh.")

    try:
        nums = [int(p) for p in parts]
    except ValueError as exc:
        raise ValueError("DDL should contain numbers only.") from exc

    if len(nums) == 4:
        year, month, day, hour = nums
    elif len(nums) == 3:
        year = now.year
        month, day, hour = nums
    else:
        year = now.year
        month = now.month
        day, hour = nums

    if year < 100:
        year = 2000 + year

    try:
        return datetime(year=year, month=month, day=day, hour=hour, minute=0, second=0, microsecond=0)
    except ValueError as exc:
        raise ValueError("Invalid date value.") from exc
