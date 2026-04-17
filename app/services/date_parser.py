from __future__ import annotations

from datetime import datetime


def parse_due_text(raw: str, now: datetime | None = None) -> datetime:
    text = raw.strip().replace("/", "-").replace(".", "-")
    if not text:
        raise ValueError("截止时间不能为空。请使用“年-月-日-时”或“月-日-时”，例如：26-03-20-14 或 3-20-14。")

    now = now or datetime.now()
    parts = [p for p in text.split("-") if p]
    if len(parts) not in {2, 3, 4}:
        raise ValueError("截止时间格式不正确。请使用“年-月-日-时”“月-日-时”或“日-时”，例如：26-03-20-14、3-20-14。")

    try:
        nums = [int(p) for p in parts]
    except ValueError as exc:
        raise ValueError("截止时间只能包含数字和连接符“-”。例如：3-20-14。") from exc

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
        raise ValueError("日期值无效。请检查月份、日期和小时是否正确，例如：3-20-14。") from exc
