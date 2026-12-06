"""Dialogue state: everything the assistant remembers between turns."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class DialogueState:
    stage: str = "collecting"          # collecting | awaiting_confirmation | completed
    pickup_city: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    car_type: Optional[str] = None
    driver_age: Optional[int] = None
    customer_name: Optional[str] = None
    pending: Optional[str] = None      # slot the assistant asked for last (resolves bare answers)
    pending_duration: Optional[int] = None   # "for 3 days" given before a pickup date
    ambiguous_date: Optional[date] = None    # a date whose role (pickup/return) is unclear
    availability: Optional[dict] = None
    availability_key: Optional[tuple] = None
    quote: Optional[dict] = None
    booking_id: Optional[str] = None
    last_booking_id: Optional[str] = None
    turn: int = 0
    fallback_count: int = 0

    def has_any_slot(self) -> bool:
        return any([self.pickup_city, self.start_date, self.end_date, self.car_type,
                    self.driver_age, self.customer_name, self.pending_duration])

    def to_dict(self) -> dict:
        return {
            "stage": self.stage, "pickup_city": self.pickup_city,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "car_type": self.car_type, "driver_age": self.driver_age,
            "customer_name": self.customer_name, "pending": self.pending,
            "ambiguous_date": self.ambiguous_date.isoformat() if self.ambiguous_date else None,
            "booking_id": self.booking_id, "turn": self.turn,
        }
