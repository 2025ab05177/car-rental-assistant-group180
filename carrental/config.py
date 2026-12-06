"""Central configuration: paths, business-rule constants and an injectable clock."""
from __future__ import annotations

import os
from datetime import date, datetime, time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RUNTIME_DIR = ROOT / "runtime"

# --- business rules (mirrored in data/policies.json; tests check the mirror) ---
MIN_RENTAL_DAYS = 1
MAX_RENTAL_DAYS = 30
MAX_ADVANCE_DAYS = 180
MIN_DRIVER_AGE = 21
MAX_DRIVER_AGE = 75
GST_RATE = 0.18
HOLD_HOURS = 24
LATE_GRACE_MINUTES = 60
LATE_HOURLY_PCT = 25          # % of daily rate per started hour after grace, capped at 1 day
PICKUP_TIME = "10:00 AM"


class Clock:
    """Injectable clock so that experiments are reproducible (`--today 2026-12-05`)."""

    def __init__(self, today: Optional[date] = None):
        env = os.getenv("CARRENTAL_TODAY")
        if today is None and env:
            today = date.fromisoformat(env)
        self._fixed = today

    def today(self) -> date:
        return self._fixed or date.today()

    def now(self) -> datetime:
        if self._fixed:
            return datetime.combine(self._fixed, time(10, 0))
        return datetime.now().replace(microsecond=0)
