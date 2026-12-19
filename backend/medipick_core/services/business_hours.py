"""
MediPick — Shared Business-Hours SLA Helper.

Computes working-hour deadlines (e.g., Pharmacy-First dispute escalation SLA)
using each branch's `RoPharmacySettings.weekly_hours` and `holidays` in Sri Lanka
local time (`LOCAL_TZ`), pausing the clock outside operating hours and on
closed days / public holidays.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from medipick_core.utils.timeutil import LOCAL_TZ, as_aware, utcnow

DEFAULT_WALL_CLOCK_SLA_HOURS = 24
BUSINESS_DISPUTE_SLA_MINUTES = 12 * 60  # 12 open working hours (~1 pharmacy business day)


def _parse_clock(raw: object) -> time | None:
    text = str(raw or "").strip().upper()
    if not text:
        return None
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def _holiday_dates(holidays: list[dict[str, Any]] | None) -> set[date]:
    out: set[date] = set()
    for item in holidays or []:
        if not isinstance(item, dict):
            continue
        raw = str(item.get("date") or "").strip()
        try:
            out.add(date.fromisoformat(raw))
        except ValueError:
            continue
    return out


def _day_map(weekly_hours: list[dict[str, Any]] | None) -> dict[int, dict[str, Any]]:
    """Map Python weekday (0=Monday..6=Sunday) to schedule row."""
    names = {
        "monday": 0, "mon": 0,
        "tuesday": 1, "tue": 1,
        "wednesday": 2, "wed": 2,
        "thursday": 3, "thu": 3,
        "friday": 4, "fri": 4,
        "saturday": 5, "sat": 5,
        "sunday": 6, "sun": 6,
    }
    mapping: dict[int, dict[str, Any]] = {}
    for row in weekly_hours or []:
        if not isinstance(row, dict):
            continue
        key = str(row.get("dayName") or row.get("shortName") or "").strip().lower()
        if key in names:
            mapping[names[key]] = row
    return mapping


def _day_window(day_date: date, row: dict[str, Any], closed_dates: set[date]) -> tuple[datetime, datetime] | None:
    if day_date in closed_dates:
        return None
    if not bool(row.get("isOpen", True)):
        return None
    day_start = datetime.combine(day_date, time.min, tzinfo=LOCAL_TZ)
    if bool(row.get("is24Hours", False)):
        return day_start, day_start + timedelta(days=1)

    open_t = _parse_clock(row.get("openTime"))
    close_t = _parse_clock(row.get("closeTime"))
    if open_t is None or close_t is None:
        return day_start, day_start + timedelta(days=1)

    start_dt = datetime.combine(day_date, open_t, tzinfo=LOCAL_TZ)
    end_dt = datetime.combine(day_date, close_t, tzinfo=LOCAL_TZ)
    if end_dt <= start_dt:
        end_dt += timedelta(days=1)
    return start_dt, end_dt


def add_business_minutes(
    start: datetime,
    minutes: int,
    *,
    weekly_hours: list[dict[str, Any]] | None = None,
    holidays: list[dict[str, Any]] | None = None,
) -> datetime:
    """
    Advance `start` by `minutes` of open pharmacy working time.
    Falls back to 24-hour wall-clock time when no weekly schedule is configured.
    """
    base = as_aware(start).astimezone(LOCAL_TZ)
    dmap = _day_map(weekly_hours)
    if not dmap:
        return base + timedelta(hours=DEFAULT_WALL_CLOCK_SLA_HOURS)

    closed_dates = _holiday_dates(holidays)
    remaining = max(0.0, float(minutes))
    cursor = base

    for offset in range(60):
        day_date = (base + timedelta(days=offset)).date()
        row = dmap.get(day_date.weekday())
        if row is None:
            continue
        window = _day_window(day_date, row, closed_dates)
        if window is None:
            continue
        win_start, win_end = window
        effective_start = max(cursor, win_start)
        if effective_start >= win_end:
            continue
        avail = (win_end - effective_start).total_seconds() / 60.0
        if remaining <= avail:
            return effective_start + timedelta(minutes=remaining)
        remaining -= avail
        cursor = win_end

    # Safety fallback if all 60 days were marked closed
    return base + timedelta(hours=DEFAULT_WALL_CLOCK_SLA_HOURS)


def _format_clock(dt: datetime) -> str:
    return dt.astimezone(LOCAL_TZ).strftime("%I:%M %p").lstrip("0")


def _format_next_open(now_local: datetime, open_dt: datetime) -> str:
    clock = _format_clock(open_dt)
    delta_days = (open_dt.date() - now_local.date()).days
    if delta_days == 0:
        return f"Today {clock}"
    if delta_days == 1:
        return f"Tomorrow {clock}"
    return f"{open_dt.strftime('%a')} {clock}"


def schedule_status(
    now: datetime | None = None,
    *,
    weekly_hours: list[dict[str, Any]] | None = None,
    holidays: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Evaluate whether a branch is currently within operating hours and when it next opens/closes.
    If no weekly_hours are configured, treats the branch as within schedule.
    """
    ref = as_aware(now or utcnow()).astimezone(LOCAL_TZ)
    dmap = _day_map(weekly_hours)
    if not dmap:
        return {
            "is_within_hours": True,
            "next_open_at": None,
            "next_open_label": None,
            "closes_at_label": None,
        }

    closed_dates = _holiday_dates(holidays)
    # Check yesterday too in case an overnight shift spans midnight
    for offset in (-1, 0):
        day_date = (ref + timedelta(days=offset)).date()
        row = dmap.get(day_date.weekday())
        if row is None:
            continue
        window = _day_window(day_date, row, closed_dates)
        if window is None:
            continue
        win_start, win_end = window
        if win_start <= ref < win_end:
            return {
                "is_within_hours": True,
                "next_open_at": None,
                "next_open_label": None,
                "closes_at_label": "24 Hours" if bool(row.get("is24Hours", False)) else _format_clock(win_end),
            }

    # Currently closed — find next opening window
    for offset in range(0, 30):
        day_date = (ref + timedelta(days=offset)).date()
        row = dmap.get(day_date.weekday())
        if row is None:
            continue
        window = _day_window(day_date, row, closed_dates)
        if window is None:
            continue
        win_start, _ = window
        if win_start > ref:
            return {
                "is_within_hours": False,
                "next_open_at": win_start,
                "next_open_label": _format_next_open(ref, win_start),
                "closes_at_label": None,
            }

    return {
        "is_within_hours": False,
        "next_open_at": None,
        "next_open_label": None,
        "closes_at_label": None,
    }


def next_open_time(
    start: datetime,
    *,
    weekly_hours: list[dict[str, Any]] | None = None,
    holidays: list[dict[str, Any]] | None = None,
) -> datetime:
    """Return `start` if within open hours, otherwise the start of the next open window."""
    status = schedule_status(start, weekly_hours=weekly_hours, holidays=holidays)
    if status["is_within_hours"] or status["next_open_at"] is None:
        return as_aware(start)
    return status["next_open_at"]


def business_minutes_between(
    start: datetime,
    end: datetime,
    *,
    weekly_hours: list[dict[str, Any]] | None = None,
    holidays: list[dict[str, Any]] | None = None,
) -> float:
    """
    Count open pharmacy working minutes between `start` and `end`.
    Falls back to wall-clock minutes when no weekly_hours are configured.
    """
    s = as_aware(start).astimezone(LOCAL_TZ)
    e = as_aware(end).astimezone(LOCAL_TZ)
    if e <= s:
        return 0.0
    dmap = _day_map(weekly_hours)
    if not dmap:
        return (e - s).total_seconds() / 60.0

    closed_dates = _holiday_dates(holidays)
    total_days = (e.date() - s.date()).days
    total_minutes = 0.0
    for offset in range(-1, min(total_days + 2, 120)):
        day_date = (s + timedelta(days=offset)).date()
        row = dmap.get(day_date.weekday())
        if row is None:
            continue
        window = _day_window(day_date, row, closed_dates)
        if window is None:
            continue
        win_start, win_end = window
        overlap_start = max(s, win_start)
        overlap_end = min(e, win_end)
        if overlap_end > overlap_start:
            total_minutes += (overlap_end - overlap_start).total_seconds() / 60.0
    return total_minutes


def effective_intake_status(pharmacy: Any, now: datetime | None = None) -> str:
    """
    Resolve the pharmacy's live intake status ('OPEN', 'BUSY', 'PAUSED', 'OFFLINE'),
    honoring auto-reset `intake_status_until` timers.
    """
    ref = as_aware(now or utcnow())
    raw = str(getattr(pharmacy, "intake_status", None) or ("OPEN" if getattr(pharmacy, "is_open", True) else "OFFLINE")).upper()
    if raw not in ("OPEN", "BUSY", "PAUSED", "OFFLINE"):
        raw = "OPEN" if getattr(pharmacy, "is_open", True) else "OFFLINE"
    until = getattr(pharmacy, "intake_status_until", None)
    if raw in ("BUSY", "PAUSED") and until is not None and as_aware(until) <= ref:
        return "OPEN"
    return raw
