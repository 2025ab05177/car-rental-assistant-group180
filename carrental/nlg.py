"""Response templates. Every number shown to the user comes from the catalog / back end."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from . import config as C
from .data import Catalog


def inr(n: int) -> str:
    return f"Rs {n:,}"


def a(car: str, cap: bool = False) -> str:
    """Indefinite article + car type: "a Sedan", "an SUV" (cap=True -> "A Sedan")."""
    art = "an" if car in ("SUV", "MPV") else "a"
    return f"{art.capitalize() if cap else art} {car}"


def fmt(d: date) -> str:
    return f"{d:%a %d %b %Y}"


def date_range(s: date, e: date) -> str:
    return f"{fmt(s)} -> {fmt(e)} ({(e - s).days} day{'s' if (e - s).days != 1 else ''})"


WELCOME = ("Hi! I'm the Car Rental Assistant. I can check availability, explain deposit and late-return rules, "
           "and place a 24-hour hold on a rental car.")
EXAMPLE = 'For example: "I need a sedan in Hyderabad from 18 Dec to 21 Dec".'
HELP = ("I can: (1) book a rental car - tell me the pickup city, dates and car type; (2) answer questions about the rental "
        "policy (deposit, late return, cancellation, fuel, documents); (3) look up a booking by ID (e.g. CR-900001). "
        "I can't book flights, hotels, taxis or bikes. " + EXAMPLE)
OUT_OF_SCOPE = ("That's outside what I can do - I only handle self-drive car rentals (booking, policy questions and booking lookup).")


def city_list(cat: Catalog) -> str:
    return ", ".join(cat.cities)


def car_options(cat: Catalog, city: Optional[str] = None) -> str:
    types = cat.car_types_in(city) if city else list(cat.cars)
    return "; ".join(f"{t} ({inr(cat.rate(t))}/day, {cat.cars[t]['seats']} seats)" for t in types)


def prompt_for(slot: str, cat: Catalog, city: Optional[str], start: Optional[date] = None) -> str:
    if slot == "pickup_city":
        return f"Which city would you like to pick the car up in? We operate in {city_list(cat)}."
    if slot == "dates":
        return "What are your pickup and return dates? (e.g. '18 Dec to 21 Dec')"
    if slot == "start_date":
        return "What is your pickup date?"
    if slot == "end_date":
        return f"What is your return date? (pickup is {fmt(start)})" if start else "What is your return date?"
    if slot == "car_type":
        return f"Which car type would you like? Options{' in ' + city if city else ''}: {car_options(cat, city)}."
    if slot == "driver_age":
        return f"How old is the driver? (minimum {C.MIN_DRIVER_AGE}; Luxury cars need {25}+)"
    if slot == "customer_name":
        return "What name should the hold be placed under?"
    raise KeyError(slot)


def summary(st, quote: dict, cat: Catalog) -> str:
    car = cat.cars[st.car_type]
    return "\n".join([
        "Here's your rental summary - please review:",
        f"  - City (pickup and return): {st.pickup_city}",
        f"  - Dates: {date_range(st.start_date, st.end_date)}; pickup/return time {C.PICKUP_TIME}",
        f"  - Car: {st.car_type} ({car['model']}), {car['seats']} seats",
        f"  - Driver: {st.customer_name}, age {st.driver_age}",
        f"  - Rent: {inr(quote['daily_rate'])} x {quote['days']} days = {inr(quote['subtotal'])} + 18% GST {inr(quote['gst'])} = {inr(quote['total'])}",
        f"  - Refundable security deposit: {inr(quote['deposit'])} (blocked on your card at pickup)",
        f"  - Late return: {C.LATE_GRACE_MINUTES}-minute grace, then {C.LATE_HOURLY_PCT}% of the daily rate per started hour (max one day's rent)",
        f"Shall I place a {C.HOLD_HOURS}-hour hold on this booking? (yes / no, or tell me what to change)",
    ])


def available_msg(res: dict) -> str:
    s, e = date.fromisoformat(res["start"]), date.fromisoformat(res["end"])
    return (f"Good news: {a(res['car_type'])} is available in {res['city']} for {fmt(s)} -> {fmt(e)} "
            f"({res['free_units']} of {res['total_units']} cars free).")


def unavailable_msg(res: dict, cat: Catalog) -> str:
    s, e = date.fromisoformat(res["start"]), date.fromisoformat(res["end"])
    if res["total_units"] == 0:
        types = cat.car_types_in(res["city"])
        return (f"Sorry, we don't offer {a(res['car_type'])} in {res['city']}. "
                f"Available there: {', '.join(types)}. Which would you like instead?")
    lines = [f"Sorry, no {res['car_type']} is available in {res['city']} for {fmt(s)} -> {fmt(e)}."]
    alt = res.get("alternatives", {})
    if alt.get("other_car_types"):
        lines.append("  - Other car types free on those dates: " + ", ".join(
            f"{t} ({inr(cat.rate(t))}/day)" for t in alt["other_car_types"]))
    if alt.get("other_dates"):
        lines.append(f"  - The same {res['car_type']} on nearby dates: " + " or ".join(
            f"{date.fromisoformat(a):%d %b} -> {date.fromisoformat(b):%d %b %Y}" for a, b in alt["other_dates"]))
    lines.append("Tell me which option you'd like, or change the city/dates.")
    return "\n".join(lines)


def hold_confirmed(rec: dict, quote: dict) -> str:
    exp = datetime.fromisoformat(rec["expires_at"])
    return "\n".join([
        f"Done - your hold is placed. Booking ID: {rec['id']}",
        f"  - {rec['car_type']} in {rec['pickup_city']}, {fmt(date.fromisoformat(rec['start_date']))} -> {fmt(date.fromisoformat(rec['end_date']))}, driver {rec['customer_name']}",
        f"  - Total rent {inr(quote['total'])}; refundable deposit {inr(quote['deposit'])} blocked at pickup",
        f"  - The hold is valid until {exp:%d %b %Y, %H:%M}; unconfirmed holds expire automatically.",
        f"  - At pickup bring your original driving licence, a government photo ID and a card in your name.",
        f"You can ask me for the status of {rec['id']} any time. Anything else?",
    ])


def booking_status(rec: dict) -> str:
    return (f"Booking {rec['id']} - status {rec['status']}: {rec['car_type']} in {rec['pickup_city']}, "
            f"{fmt(date.fromisoformat(rec['start_date']))} -> {fmt(date.fromisoformat(rec['end_date']))}, "
            f"driver {rec['customer_name']}.")


SERVICE_DOWN = ("The booking service is not responding right now, so I could not {what}. Nothing has been changed or booked. "
                "Please try again in a moment (just send your message again).")
