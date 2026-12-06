"""Mock rental back end: availability lookup, quote, hold creation and booking lookup.

Everything is synthetic. Bookings occupy the nights [start, end), so a car returned on the
day another customer picks it up is free for that customer.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from .. import config as C
from .. import rules
from ..data import Catalog


class ServiceError(Exception):
    """The back end is down / timed out (real failure, not a business 'no')."""


class UnavailableError(Exception):
    """The requested car is no longer available at the time of the write."""


class MockBackend:
    def __init__(self, catalog: Catalog, clock: C.Clock, store_path: Optional[Path] = None):
        self.catalog, self.clock = catalog, clock
        self.store_path = Path(store_path) if store_path else None
        self.outage = False                       # fault injection for failure-handling tests
        self.seed: list[dict] = json.loads((C.DATA_DIR / "seed_bookings.json").read_text(encoding="utf-8"))
        self.user_holds: list[dict] = []
        if self.store_path and self.store_path.exists():
            self.user_holds = json.loads(self.store_path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------ helpers
    def _check_up(self, op: str) -> None:
        if self.outage:
            raise ServiceError(f"{op}: back-end service timed out (simulated outage)")

    def _all(self) -> list[dict]:
        return self.seed + self.user_holds

    def _active(self, b: dict) -> bool:
        if b["status"] == "CONFIRMED":
            return True
        if b["status"] == "HOLD":
            return self.clock.now() < datetime.fromisoformat(b["expires_at"])
        return False

    def _free_units(self, city: str, car: str, start: date, end: date) -> tuple[int, int]:
        total = self.catalog.fleet.get(city, {}).get(car, 0)
        busiest, day = 0, start
        while day < end:
            n = sum(1 for b in self._all()
                    if b["pickup_city"] == city and b["car_type"] == car and self._active(b)
                    and date.fromisoformat(b["start_date"]) <= day < date.fromisoformat(b["end_date"]))
            busiest = max(busiest, n)
            day += timedelta(days=1)
        return total, total - busiest

    # --------------------------------------------------------- public API
    def lookup_availability(self, city: str, car: str, start: date, end: date) -> dict:
        self._check_up("lookup_availability")
        total, free = self._free_units(city, car, start, end)
        res = {"city": city, "car_type": car, "start": start.isoformat(), "end": end.isoformat(),
               "total_units": total, "free_units": max(free, 0), "available": free >= 1}
        if not res["available"]:
            others = [t for t in self.catalog.car_types_in(city) if t != car
                      and self._free_units(city, t, start, end)[1] >= 1]
            shifts, length = [], end - start
            for delta in sorted(range(-7, 8), key=lambda d: (abs(d), d)):
                if delta == 0 or len(shifts) >= 2:
                    continue
                s2 = start + timedelta(days=delta)
                if rules.validate_start(s2, self.clock.today()) is None and self._free_units(city, car, s2, s2 + length)[1] >= 1:
                    shifts.append([s2.isoformat(), (s2 + length).isoformat()])
            res["alternatives"] = {"other_car_types": others, "other_dates": shifts}
        return res

    def get_quote(self, car: str, start: date, end: date) -> dict:
        self._check_up("get_quote")
        return rules.price_quote(self.catalog.rate(car), self.catalog.deposit(car), start, end)

    def create_hold(self, city: str, car: str, start: date, end: date, customer_name: str, driver_age: int) -> dict:
        self._check_up("create_hold")
        if self._free_units(city, car, start, end)[1] < 1:
            raise UnavailableError(f"{car} in {city} was taken for {start}..{end}")
        now = self.clock.now()
        record = {"id": f"CR-{100001 + len(self.user_holds)}", "customer_name": customer_name,
                  "pickup_city": city, "car_type": car, "start_date": start.isoformat(),
                  "end_date": end.isoformat(), "driver_age": driver_age, "status": "HOLD",
                  "created_at": now.isoformat(), "expires_at": (now + timedelta(hours=C.HOLD_HOURS)).isoformat()}
        self.user_holds.append(record)
        if self.store_path:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            self.store_path.write_text(json.dumps(self.user_holds, indent=1), encoding="utf-8")
        return dict(record)

    def get_booking(self, booking_id: str) -> Optional[dict]:
        self._check_up("get_booking")
        for b in self._all():
            if b["id"].upper() == booking_id.upper():
                rec = dict(b)
                if rec["status"] == "HOLD" and not self._active(b):
                    rec["status"] = "EXPIRED"
                return rec
        return None
