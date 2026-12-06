"""Dialogue manager: state tracking, validation, corrections, tool calls and response assembly."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

from . import config as C
from . import nlg, rules
from .config import Clock
from .data import Catalog
from .knowledge.policy_retriever import PolicyRetriever
from .nlu import NLU, NLUResult
from .services.mock_backend import MockBackend, ServiceError, UnavailableError
from .state import DialogueState

CONFIRM_Q = "Shall I go ahead and place the hold? (yes / no, or tell me what to change)"
LABEL = {"pickup_city": "pickup city", "start_date": "pickup date", "end_date": "return date",
         "car_type": "car type", "driver_age": "driver age", "customer_name": "name"}


class DialogueManager:
    def __init__(self, backend: Optional[MockBackend] = None, catalog: Optional[Catalog] = None,
                 retriever: Optional[PolicyRetriever] = None, clock: Optional[Clock] = None):
        self.clock = clock or Clock()
        self.catalog = catalog or Catalog()
        self.backend = backend or MockBackend(self.catalog, self.clock)
        self.retriever = retriever or PolicyRetriever()
        self.nlu = NLU(self.catalog, self.clock)
        self.state = DialogueState()
        self.history: list[dict] = []        # [{user, bot, tools}]
        self.turn_tools: list[str] = []
        self.last_nlu: Optional[NLUResult] = None

    # ------------------------------------------------------------------ utils
    def _call(self, name: str, *args):
        """Invoke a back-end tool and log it (used for the transcripts and for audit)."""
        try:
            result = getattr(self.backend, name)(*args)
        except ServiceError as ex:
            self.turn_tools.append(f"{name}{self._fmt_args(args)} -> SERVICE ERROR")
            raise
        except UnavailableError:
            self.turn_tools.append(f"{name}{self._fmt_args(args)} -> UNAVAILABLE")
            raise
        brief = result
        if name == "lookup_availability":
            brief = f"available={result['available']} free={result['free_units']}/{result['total_units']}"
        elif name == "get_quote":
            brief = f"total={result['total']} deposit={result['deposit']}"
        elif name == "create_hold":
            brief = f"id={result['id']} status={result['status']}"
        elif name == "get_booking":
            brief = "not found" if result is None else f"id={result['id']} status={result['status']}"
        self.turn_tools.append(f"{name}{self._fmt_args(args)} -> {brief}")
        return result

    @staticmethod
    def _fmt_args(args) -> str:
        return "(" + ", ".join(a.isoformat() if isinstance(a, date) else str(a) for a in args) + ")"

    def reset(self) -> None:
        self.state = DialogueState(turn=self.state.turn, last_booking_id=self.state.booking_id or self.state.last_booking_id)

    # -------------------------------------------------------------- main loop
    def respond(self, text: str) -> str:
        self.turn_tools = []
        st = self.state
        st.turn += 1
        nlu = self.nlu.analyze(text, st)
        if st.stage == "completed" and nlu.has_slot_info and not nlu.query_only and not nlu.entities.booking_ids \
                or (st.stage == "completed" and nlu.book_cue and not nlu.query_only):
            self.reset()
            st = self.state
            nlu = self.nlu.analyze(text, st)
        self.last_nlu = nlu
        ent, parts, understood = nlu.entities, [], False

        if nlu.reset:
            self.reset()
            return self._finish(text, "Okay, I've cleared that request - nothing was booked. " + nlg.EXAMPLE)

        if nlu.greet:
            parts.append(nlg.WELCOME)
            understood = True
        if nlu.help:
            parts.append(nlg.HELP)
            understood = True
        if nlu.oos:
            parts.append(nlg.OUT_OF_SCOPE)
            understood = True
        for bid in ent.booking_ids:
            parts.append(self._lookup_booking(bid))
            understood = True
        if nlu.list_cities:
            parts.append("We rent cars in: " + nlg.city_list(self.catalog) + ". Pickup and return must be in the same city.")
            understood = True
        if nlu.list_cars:
            parts.append("Our car types: " + nlg.car_options(self.catalog) + " (rates per day, before 18% GST).")
            understood = True
        ctx_car = ent.car_types[0] if ent.car_types else st.car_type
        if nlu.policy:
            parts.append(self._answer_policy(text, ctx_car))
            understood = True
        elif nlu.price and nlu.query_only:
            parts.append(self._answer_price(ctx_car))
            understood = True

        slot_flow = nlu.has_slot_info and not nlu.query_only
        if st.stage == "awaiting_confirmation" and not slot_flow:
            if nlu.yes:
                return self._finish(text, self._place_hold())
            if nlu.no:
                st.stage, st.pending = "collecting", None
                parts.append("No problem - nothing has been booked. What would you like to change "
                             "(city, dates, car type, driver age or name)? Or say 'start over'.")
                return self._finish(text, "\n\n".join(parts))
        if slot_flow or (nlu.book_cue and not nlu.query_only and not nlu.oos and not nlu.help):
            parts.extend(self._slot_flow(nlu))
            understood = True
        elif nlu.thanks and not understood:
            parts.append("You're welcome! Say 'start over' any time to make another booking." if st.stage == "completed"
                         else "You're welcome!")
            understood = True

        if not slot_flow and not nlu.book_cue:
            if not understood and nlu.question_like and not nlu.flags.any_non_slot():
                parts.append(self._answer_policy(text, ctx_car, soft=True))
                understood = True
            if not understood:
                st.fallback_count += 1
                parts.append("Sorry, I didn't understand that." + (
                    " " + nlg.HELP if st.fallback_count >= 2 else ""))
            if st.stage == "awaiting_confirmation":
                parts.append(CONFIRM_Q)
            elif st.stage != "completed" and (st.has_any_slot() or st.ambiguous_date):
                p = self._next_prompt(st)
                if p:
                    parts.append(p)
            elif not st.has_any_slot() and st.fallback_count == 1:
                parts.append(nlg.EXAMPLE)
        if understood:
            st.fallback_count = 0
        return self._finish(text, "\n\n".join(p for p in parts if p))

    def _finish(self, user: str, bot: str) -> str:
        self.history.append({"user": user, "bot": bot, "tools": list(self.turn_tools), "state": self.state.to_dict()})
        return bot

    # ----------------------------------------------------------- side answers
    def _lookup_booking(self, bid: str) -> str:
        try:
            rec = self._call("get_booking", bid)
        except ServiceError:
            return nlg.SERVICE_DOWN.format(what=f"look up {bid}")
        if rec is None:
            return f"I couldn't find a booking with ID {bid}. Please check the ID (format CR-123456)."
        return nlg.booking_status(rec)

    def _answer_policy(self, text: str, ctx_car: Optional[str], soft: bool = False) -> str:
        query = self.nlu.extractor.city_re.sub(" ", self.nlu.extractor.car_re.sub(" ", text))
        hits = self.retriever.search(query, k=2)
        if not hits:
            return ("I couldn't find that in our rental policy, so I won't guess. I can explain eligibility and documents, "
                    "security deposit, late return, holds and cancellation, fuel and mileage, and rental limits.")
        lines = ["Here's what our rental policy says:"]
        for h in hits:
            lines.append(f"  - {h['title']}: {h['text']} [Source: Rental Policy section {h['id']}]")
        ids = {h["id"] for h in hits}
        if ctx_car:
            rate = self.catalog.rate(ctx_car)
            if "P2" in ids:
                lines.append(f"For {nlg.a(ctx_car)}, the deposit is {nlg.inr(self.catalog.deposit(ctx_car))}.")
            if "P3" in ids:
                lines.append(f"For {nlg.a(ctx_car)} ({nlg.inr(rate)}/day): 45 min late = {nlg.inr(rules.late_fee(rate, 45))}; "
                             f"2 hours late = {nlg.inr(rules.late_fee(rate, 120))}; 6 hours late = {nlg.inr(rules.late_fee(rate, 360))}.")
        elif ids & {"P2", "P3"}:
            lines.append("Tell me the car type and I'll work out the exact amounts.")
        return "\n".join(lines)

    def _answer_price(self, ctx_car: Optional[str]) -> str:
        if ctx_car:
            return f"{nlg.a(ctx_car, cap=True)} costs {nlg.inr(self.catalog.rate(ctx_car))} per day plus 18% GST."
        return "Daily rates (plus 18% GST): " + nlg.car_options(self.catalog)

    # -------------------------------------------------------------- slot flow
    def _set(self, st: DialogueState, slot: str, value, shown_old, shown_new, sets: list, fixes: list) -> None:
        old = getattr(st, slot)
        if old == value:
            return
        setattr(st, slot, value)
        if old is None:
            sets.append(f"{LABEL[slot]}: {shown_new}")
        else:
            fixes.append(f"{LABEL[slot]} changed from {shown_old} to {shown_new}")

    def _slot_flow(self, nlu: NLUResult) -> list[str]:
        st, e, d, cat = self.state, nlu.entities, nlu.dates, self.catalog
        today = self.clock.today()
        sets: list[str] = []
        fixes: list[str] = []
        issues: list[str] = []
        st.stage = "collecting"

        if re.search(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\b\d{1,2}:\d{2}\b", nlu.text, re.I):
            issues.append(f"Note: pickup and return time are fixed at {C.PICKUP_TIME} in this version, so I can't set a different time.")

        # ---- city ---------------------------------------------------------------
        if e.ambiguous_cities:
            issues.append(f"I see more than one city ({' and '.join(e.ambiguous_cities)}), so I can't tell which one is the pickup city.")
            st.pending = "pickup_city"
        elif e.city:
            self._set(st, "pickup_city", e.city, st.pickup_city, e.city, sets, fixes)
            if e.one_way:
                issues.append(f"One-way rentals aren't available, so the car must be returned in {e.city} too "
                              f"(not {e.drop_city}). I've set pickup and return to {e.city}.")
        elif e.one_way:
            issues.append("One-way rentals aren't available - the car must be returned where it was picked up. Which city will you pick it up in?")
            st.pending = "pickup_city"
        elif e.unknown_city:
            issues.append(f"Sorry, we don't have a branch in {e.unknown_city}.")
            st.pending = "pickup_city"
        if st.car_type and st.pickup_city and st.car_type not in cat.car_types_in(st.pickup_city):
            issues.append(f"{nlg.a(st.car_type, cap=True)} isn't offered in {st.pickup_city}, so I've cleared the car type.")
            st.car_type = None

        # ---- dates --------------------------------------------------------------
        for raw in d.invalid:
            issues.append(f"'{raw}' isn't a valid calendar date.")
        upd = dict(d.updates)
        if d.ambiguous:
            st.ambiguous_date = d.ambiguous
        elif upd:
            st.ambiguous_date = None
        new_start, new_end = upd.get("start_date"), upd.get("end_date")
        if new_start:
            err = rules.validate_start(new_start, today)
            if err:
                issues.append(err)
                new_start = None
        if new_start and new_start != st.start_date:
            old = st.start_date
            st.start_date = new_start
            (sets if old is None else fixes).append(
                f"pickup date: {nlg.fmt(new_start)}" if old is None else f"pickup date changed from {nlg.fmt(old)} to {nlg.fmt(new_start)}")
            if st.end_date and not new_end and st.end_date <= new_start:
                issues.append(f"Your earlier return date ({nlg.fmt(st.end_date)}) is no longer valid with the new pickup date, so I've cleared it.")
                st.end_date = None
        if d.duration_days:
            if st.start_date and not new_end:
                new_end = st.start_date + timedelta(days=d.duration_days)
            else:
                st.pending_duration = d.duration_days
        if st.pending_duration and st.start_date and not new_end and not st.end_date:
            new_end = st.start_date + timedelta(days=st.pending_duration)
        if d.extend_days:
            base = new_end or st.end_date
            if base:
                new_end = base + timedelta(days=d.extend_days)
            else:
                issues.append("I need a return date before I can extend or shorten the rental.")
        if new_end:
            err = rules.validate_end(st.start_date, new_end, today)
            if err:
                issues.append(err)
            elif new_end != st.end_date:
                old = st.end_date
                st.end_date = new_end
                st.pending_duration = None
                (sets if old is None else fixes).append(
                    f"return date: {nlg.fmt(new_end)}" if old is None else f"return date changed from {nlg.fmt(old)} to {nlg.fmt(new_end)}")

        # ---- driver age ---------------------------------------------------------
        if e.age is not None:
            err = rules.validate_age(e.age)
            if err:
                issues.append(err)
                st.pending = "driver_age"
            else:
                self._set(st, "driver_age", e.age, st.driver_age, e.age, sets, fixes)
                if st.car_type and e.age < cat.min_age(st.car_type):
                    issues.append(f"{nlg.a(st.car_type, cap=True)} requires a driver aged {cat.min_age(st.car_type)}+, so I've cleared the car type - please pick another.")
                    st.car_type = None

        # ---- car type -----------------------------------------------------------
        if len(e.car_types) > 1:
            issues.append(f"I see more than one car type ({' and '.join(e.car_types)}). Which one would you like?")
            st.pending = "car_type"
        elif e.car_types:
            car = e.car_types[0]
            if st.pickup_city and car not in cat.car_types_in(st.pickup_city):
                issues.append(f"We don't offer {nlg.a(car)} in {st.pickup_city}. Available there: {', '.join(cat.car_types_in(st.pickup_city))}.")
                st.pending = "car_type"
            elif st.driver_age and st.driver_age < cat.min_age(car):
                issues.append(f"{nlg.a(car, cap=True)} requires a driver aged {cat.min_age(car)}+ (you said {st.driver_age}), so I've kept {st.car_type or 'no car type'} for now.")
            else:
                self._set(st, "car_type", car, st.car_type, car, sets, fixes)
        elif e.unsupported_vehicle:
            issues.append(f"We only rent cars (not {e.unsupported_vehicle}s). Options: {nlg.car_options(cat, st.pickup_city)}.")
            st.pending = "car_type"

        # ---- name ---------------------------------------------------------------
        if e.name:
            self._set(st, "customer_name", e.name, st.customer_name, e.name, sets, fixes)

        out: list[str] = []
        if fixes:
            out.append("Updated: " + "; ".join(fixes) + ".")
        if sets:
            out.append("Got it - " + "; ".join(sets) + ".")
        out.extend(issues)

        # ---- availability (re-checked automatically whenever city/dates/car change) ----
        msg, blocked = self._ensure_availability(st)
        if msg:
            out.append(msg)
        if blocked:
            return out

        prompt = self._next_prompt(st)
        if prompt:
            out.append(prompt)
            return out

        # ---- everything collected: quote + confirmation --------------------------------
        try:
            st.quote = self._call("get_quote", st.car_type, st.start_date, st.end_date)
        except ServiceError:
            out.append(nlg.SERVICE_DOWN.format(what="calculate the price"))
            return out
        st.stage, st.pending = "awaiting_confirmation", "confirmation"
        out.append(nlg.summary(st, st.quote, cat))
        return out

    def _ensure_availability(self, st: DialogueState) -> tuple[Optional[str], bool]:
        if not (st.pickup_city and st.start_date and st.end_date and st.car_type):
            st.availability, st.availability_key = None, None
            return None, False
        key = (st.pickup_city, st.car_type, st.start_date.isoformat(), st.end_date.isoformat())
        if st.availability_key == key and st.availability:
            if st.availability["available"]:
                return None, False
            return nlg.unavailable_msg(st.availability, self.catalog), True
        try:
            res = self._call("lookup_availability", st.pickup_city, st.car_type, st.start_date, st.end_date)
        except ServiceError:
            st.availability, st.availability_key = None, None
            return nlg.SERVICE_DOWN.format(what="check availability"), True
        st.availability, st.availability_key = res, key
        if res["available"]:
            return nlg.available_msg(res), False
        st.pending = None
        return nlg.unavailable_msg(res, self.catalog), True

    def _next_prompt(self, st: DialogueState) -> Optional[str]:
        if st.ambiguous_date:
            st.pending = "ambiguous_date"
            return f"{nlg.fmt(st.ambiguous_date)} - is that your pickup date or your return date?"
        order = []
        if not st.pickup_city:
            order.append("pickup_city")
        if not st.start_date and not st.end_date:
            order.append("dates")
        elif not st.start_date:
            order.append("start_date")
        elif not st.end_date:
            order.append("end_date")
        if not st.car_type:
            order.append("car_type")
        if not st.driver_age:
            order.append("driver_age")
        if not st.customer_name:
            order.append("customer_name")
        if not order:
            return None
        st.pending = order[0]
        return nlg.prompt_for(order[0], self.catalog, st.pickup_city, st.start_date)

    # ------------------------------------------------------------- write path
    def _place_hold(self) -> str:
        st = self.state
        try:
            rec = self._call("create_hold", st.pickup_city, st.car_type, st.start_date, st.end_date,
                             st.customer_name, st.driver_age)
        except ServiceError:
            return ("I could not place the hold: the booking service returned an error. NO booking was created. "
                    "Say 'yes' to try again, or 'start over'.")
        except UnavailableError:
            st.stage, st.availability, st.availability_key = "collecting", None, None
            msg, _ = self._ensure_availability(st)
            return "Sorry - that car was just taken, so NO booking was created.\n" + (msg or "")
        st.stage, st.booking_id, st.pending = "completed", rec["id"], None
        return nlg.hold_confirmed(rec, st.quote)
