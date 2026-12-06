"""NLU pipeline: text -> intent flags + entities + resolved date slots."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from ..config import Clock
from ..data import Catalog
from ..state import DialogueState
from .dates import DateResolution, parse_dates, resolve_dates
from .entities import EntityExtractor, Entities
from .intents import Flags, detect_flags


@dataclass
class NLUResult:
    text: str
    flags: Flags
    entities: Entities
    dates: DateResolution
    has_slot_info: bool = False
    query_only: bool = False

    # convenience pass-throughs
    def __getattr__(self, item):
        return getattr(self.flags, item)


class NLU:
    def __init__(self, catalog: Catalog, clock: Clock):
        self.catalog, self.clock = catalog, clock
        self.extractor = EntityExtractor(catalog)

    def analyze(self, text: str, st: DialogueState) -> NLUResult:
        flags = detect_flags(text)
        if flags.reset:
            flags.yes = flags.no = False
        bare_ok = not flags.any_non_slot()
        ent = self.extractor.extract(text, st.pending, bare_ok)
        dp = parse_dates(text, self.clock.today())
        # A policy question ("what about late return?") is never an answer to "pickup or return date?".
        pending_amb = None if flags.policy else st.ambiguous_date
        dres = resolve_dates(dp, st.pending, st.start_date, st.end_date, pending_amb, text)
        if flags.oos and not re.search(r"\b(?:cars?|rent|rental|hire)\b", text, re.I) and not ent.car_types:
            ent, dres = Entities(booking_ids=ent.booking_ids), DateResolution()   # e.g. "book a flight to Delhi"
        res = NLUResult(text, flags, ent, dres)
        res.has_slot_info = bool(
            ent.city or ent.ambiguous_cities or ent.unknown_city or ent.one_way or ent.car_types
            or ent.unsupported_vehicle or ent.age is not None or ent.name or dres.updates or dres.ambiguous
            or dres.duration_days or dres.extend_days or dres.invalid)
        queryish = flags.policy or flags.price or flags.list_cars or flags.list_cities
        res.query_only = bool(queryish and not flags.book_cue and not (
            ent.city or ent.unknown_city or ent.age is not None or ent.name or dres.updates
            or dres.duration_days or dres.extend_days))
        return res
