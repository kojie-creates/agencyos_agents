"""
Report Cadence Evaluation Helpers — WQ-UNI-222
===============================================
Governed artifact — do not modify without architectural review.

Pure cadence evaluation functions for determining whether a scheduled
report should fire at a given instant.

Authority: WQ-UNI-222 §2
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from src.protocols.runtime.reporting.schemas import ReportCadence, CadenceType


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def _start_of_day(dt: datetime) -> datetime:
    """Return the start of the day (00:00:00) in UTC."""
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def _start_of_week(dt: datetime) -> datetime:
    """Return the Monday of the current week at 00:00:00 UTC."""
    # Python weekday(): Monday=0, Sunday=6
    days_since_monday = dt.weekday()
    monday = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    from datetime import timedelta
    return monday - timedelta(days=days_since_monday)


def _start_of_month(dt: datetime) -> datetime:
    """Return the first day of the current month at 00:00:00 UTC."""
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _end_of_month(dt: datetime) -> datetime:
    """Return the last day of the current month at 23:59:59.999999 UTC."""
    # Move to next month, then go back one day
    if dt.month == 12:
        next_month = dt.replace(day=1, month=1, year=dt.year + 1,
                                hour=0, minute=0, second=0, microsecond=0)
    else:
        next_month = dt.replace(day=1, month=dt.month + 1,
                                hour=0, minute=0, second=0, microsecond=0)
    from datetime import timedelta
    return next_month - timedelta(microseconds=1)


def _is_end_of_month(dt: datetime) -> bool:
    """Return True if dt is the last day of the month."""
    return dt.date() == _end_of_month(dt).date()


def _window_for_daily(
    current_hour_utc: int,
    cadence_hour_utc: int,
) -> Tuple[str, str]:
    """
    Compute the window for a daily cadence report.

    Returns (window_start, window_end) as ISO8601 strings.
    The window covers the full prior calendar day.
    """
    from datetime import datetime, timedelta

    now_utc = datetime.now(timezone.utc)

    # Previous calendar day
    prior_day = (now_utc - timedelta(days=1)).date()

    window_start = datetime.combine(
        prior_day,
        datetime.min.time(),
        tzinfo=timezone.utc,
    ).isoformat()

    window_end = datetime.combine(
        prior_day,
        datetime.max.time(),
        tzinfo=timezone.utc,
    ).isoformat()

    return window_start, window_end


def _window_for_weekly(
    current_hour_utc: int,
    cadence_hour_utc: int,
    day_of_week: int,
) -> Tuple[str, str]:
    """
    Compute the window for a weekly cadence report.

    day_of_week: 0=Mon … 6=Sun
    Returns (window_start, window_end) as ISO8601 strings.
    The window covers the Monday–Sunday of the prior week.
    """
    from datetime import datetime, timedelta

    now_utc = datetime.now(timezone.utc)
    today_weekday = now_utc.weekday()  # 0=Mon

    # Days since last Monday
    days_since_last_monday = today_weekday
    last_monday_date = (now_utc - timedelta(days=days_since_last_monday)).date()

    # Start of last week Monday
    window_start_date = last_monday_date - timedelta(weeks=1)

    window_start = datetime.combine(
        window_start_date,
        datetime.min.time(),
        tzinfo=timezone.utc,
    ).isoformat()

    # End of last week Sunday
    window_end_date = window_start_date + timedelta(days=6)
    window_end = datetime.combine(
        window_end_date,
        datetime.max.time(),
        tzinfo=timezone.utc,
    ).isoformat()

    return window_start, window_end


def _window_for_monthly(
    current_hour_utc: int,
    cadence_hour_utc: int,
    day_of_month: int,
) -> Tuple[str, str]:
    """
    Compute the window for a monthly cadence report.

    day_of_month: 1–31; 0 = end-of-month
    Returns (window_start, window_end) as ISO8601 strings.
    The window covers the prior calendar month.
    """
    from datetime import datetime, timedelta

    now_utc = datetime.now(timezone.utc)

    # Prior month
    if now_utc.month == 1:
        prior_month_start = now_utc.replace(
            year=now_utc.year - 1, month=12, day=1,
            hour=0, minute=0, second=0, microsecond=0,
        )
    else:
        prior_month_start = now_utc.replace(
            month=now_utc.month - 1, day=1,
            hour=0, minute=0, second=0, microsecond=0,
        )

    # End of prior month
    prior_month_end = _end_of_month(
        prior_month_start.replace(day=1)
    )

    return prior_month_start.isoformat(), prior_month_end.isoformat()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def should_fire_now(cadence: ReportCadence, *, now_fn=None) -> bool:
    """
    Return True if the given cadence should fire at the current instant.

    Parameters
    ----------
    cadence:
        The ReportCadence to evaluate.
    now_fn:
        Optional () -> datetime (UTC). Defaults to datetime.now(timezone.utc).
        Exists solely for deterministic testing.

    Returns
    -------
    bool
        True if the report should fire now.
    """
    if now_fn is None:
        now_fn = lambda: datetime.now(timezone.utc)

    now = now_fn()
    current_hour = now.hour

    if cadence.cadence_type == CadenceType.DAILY.value:
        return current_hour == cadence.hour_utc

    elif cadence.cadence_type == CadenceType.WEEKLY.value:
        # Fire if it is the configured day_of_week AND the hour matches
        if now.weekday() != cadence.day_of_week:
            return False
        return current_hour == cadence.hour_utc

    elif cadence.cadence_type == CadenceType.MONTHLY.value:
        # Fire on the configured day_of_month (or last day if day_of_month=0)
        if cadence.day_of_month == 0:
            return _is_end_of_month(now) and current_hour == cadence.hour_utc
        return now.day == cadence.day_of_month and current_hour == cadence.hour_utc

    return False


def get_window(
    cadence: ReportCadence,
    *,
    now_fn=None,
) -> Tuple[str, str]:
    """
    Compute the reporting window for a cadence.

    Parameters
    ----------
    cadence:
        The ReportCadence to evaluate.
    now_fn:
        Optional () -> datetime (UTC). Defaults to datetime.now(timezone.utc).
        Exists solely for deterministic testing.

    Returns
    -------
    Tuple[str, str]
        (window_start, window_end) as ISO8601 UTC strings.
    """
    if now_fn is None:
        now_fn = lambda: datetime.now(timezone.utc)

    now = now_fn()
    current_hour = now.hour

    if cadence.cadence_type == CadenceType.DAILY.value:
        return _window_for_daily(current_hour, cadence.hour_utc)

    elif cadence.cadence_type == CadenceType.WEEKLY.value:
        return _window_for_weekly(
            current_hour, cadence.hour_utc,
            cadence.day_of_week,
        )

    elif cadence.cadence_type == CadenceType.MONTHLY.value:
        return _window_for_monthly(
            current_hour, cadence.hour_utc,
            cadence.day_of_month,
        )

    raise ValueError(f"Unknown cadence_type: {cadence.cadence_type}")
