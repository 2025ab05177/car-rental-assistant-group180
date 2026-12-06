"""Pure business rules shared by the dialogue manager and the mock back end."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Optional

from . import config as C


def validate_start(start: date, today: date) -> Optional[str]:
    if start < today:
        return f"{start:%d %b %Y} is in the past, so it can't be a pickup date."
    if start > today + timedelta(days=C.MAX_ADVANCE_DAYS):
        return f"We accept bookings only up to {C.MAX_ADVANCE_DAYS} days in advance (latest pickup {today + timedelta(days=C.MAX_ADVANCE_DAYS):%d %b %Y})."
    return None


def validate_end(start: Optional[date], end: date, today: date) -> Optional[str]:
    if end <= today:
        return f"{end:%d %b %Y} is not in the future, so it can't be a return date."
    if start is not None:
        if end <= start:
            return f"The return date ({end:%d %b %Y}) must be after the pickup date ({start:%d %b %Y})."
        if (end - start).days > C.MAX_RENTAL_DAYS:
            return f"A rental can last at most {C.MAX_RENTAL_DAYS} days; {start:%d %b} to {end:%d %b} is {(end - start).days} days."
    return None


def validate_age(age: int) -> Optional[str]:
    if age < C.MIN_DRIVER_AGE:
        return f"Sorry, the driver must be at least {C.MIN_DRIVER_AGE} years old (you said {age})."
    if age > C.MAX_DRIVER_AGE:
        return f"Sorry, the driver can be at most {C.MAX_DRIVER_AGE} years old (you said {age})."
    return None


def rental_days(start: date, end: date) -> int:
    return (end - start).days


def price_quote(daily_rate: int, deposit: int, start: date, end: date) -> dict:
    days = rental_days(start, end)
    subtotal = daily_rate * days
    gst = round(subtotal * C.GST_RATE)
    return {"days": days, "daily_rate": daily_rate, "subtotal": subtotal, "gst": gst,
            "total": subtotal + gst, "deposit": deposit}


def late_fee(daily_rate: int, minutes_late: int) -> int:
    """60-minute grace, then 25% of the daily rate per started hour, capped at one full day."""
    if minutes_late <= C.LATE_GRACE_MINUTES:
        return 0
    hours = math.ceil((minutes_late - C.LATE_GRACE_MINUTES) / 60)
    return min(daily_rate, round(daily_rate * C.LATE_HOURLY_PCT / 100 * hours))
