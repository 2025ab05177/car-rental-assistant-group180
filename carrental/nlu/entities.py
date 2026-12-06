"""Entity extraction: city, car type, driver age, customer name, booking id."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Optional

from ..data import Catalog

STOP_CAPS = {"india", "today", "tomorrow", "night", "morning", "evening", "afternoon", "least", "case",
             "general", "time", "total", "advance", "the", "this", "next", "january", "february", "march",
             "april", "may", "june", "july", "august", "september", "october", "november", "december",
             "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "sir", "madam"}
UNSUPPORTED_VEHICLE = re.compile(r"\b(bikes?|scooters?|scooty|motorcycles?|bicycles?|buses|bus|trucks?|lorry|"
                                 r"tempo|tractor|rickshaw|campervan|caravan|helicopter|boat)\b", re.I)
NAME_STOP = {"and", "please", "thanks", "thank", "you", "for", "i", "im", "am", "my", "age", "is", "the", "car", "need"}
NAME_PREFIX = re.compile(r"^\s*(?:it\s+is|it's|its|i\s+am|i'm|im|this\s+is|my\s+name\s+is)\s+", re.I)
NAME_RE = re.compile(r"\b(?:my\s+name\s+is|name\s+is|name\s*:|this\s+is|call\s+me|under\s+the\s+name(?:\s+of)?|"
                     r"booking\s+(?:is\s+)?for|in\s+the\s+name\s+of|name's)\s+"
                     r"([A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){0,3})", re.I)
AGE_RES = [
    re.compile(r"\b(?:i\s*am|i'm|im|am|aged?|age\s+is|driver(?:'s)?\s+age(?:\s+is)?|driver\s+is)\s*:?\s*(\d{2})\b"
               r"(?!\s*(?:days?|nights?|km|people|persons?|passengers?|adults?|seater|seats?|%|/))"),
    re.compile(r"\b(\d{2})\s*(?:years?|yrs?)(?:\s*old)?\b"),
    re.compile(r"\b(\d{2})\s*(?:y/o|yo)\b"),
]
BOOKING_ID_RE = re.compile(r"\bCR[-\s]?(\d{6})\b", re.I)
DROP_CUE = re.compile(r"(?:drop(?:[\s-]?off)?|return(?:ing)?|leave|deliver\w*|hand\s*back)\s*(?:it|the\s+car|car)?\s*"
                      r"(?:in|at|to|off\s+at)?\s*$")


@dataclass
class Entities:
    city: Optional[str] = None
    ambiguous_cities: list = field(default_factory=list)
    drop_city: Optional[str] = None          # a different return city -> one-way request
    one_way: bool = False
    unknown_city: Optional[str] = None
    car_types: list = field(default_factory=list)
    unsupported_vehicle: Optional[str] = None
    age: Optional[int] = None
    name: Optional[str] = None
    booking_ids: list = field(default_factory=list)


class EntityExtractor:
    def __init__(self, catalog: Catalog):
        self.cat = catalog
        names = sorted(catalog.city_alias, key=len, reverse=True)
        self.city_re = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b", re.I)
        cars = sorted(catalog.car_alias, key=len, reverse=True)
        alt = "|".join(re.escape(n) for n in cars)
        self.car_re = re.compile(r"(?<![\w-])(" + alt + r")(?![\w-])", re.I)
        self.neg_car_re = re.compile(r"\b(?:instead\s+of|rather\s+than|not|no|except|other\s+than)\s+(?:an?\s+|the\s+)?(?:" + alt + r")(?![\w-])", re.I)

    # ---------------------------------------------------------------- cities
    def _role(self, text: str, pos: int, has_prior: bool) -> str:
        before = text[max(0, pos - 28):pos].lower()
        if DROP_CUE.search(before):
            return "drop"
        if has_prior and re.search(r"\bto\s*$", before):
            return "drop"
        return "pickup"

    def _fuzzy_city(self, word: str) -> Optional[str]:
        hit = difflib.get_close_matches(word.lower(), list(self.cat.city_alias), n=1, cutoff=0.8)
        return self.cat.city_alias[hit[0]] if hit else None

    def _cities(self, text: str, pending: Optional[str], bare_ok: bool, ent: Entities) -> None:
        pickups, drops = [], []
        for m in self.city_re.finditer(text):
            name = self.cat.city_alias[m.group(1).lower()]
            role = self._role(text, m.start(), bool(pickups or drops))
            (drops if role == "drop" else pickups).append(name)
        unknown_pick, unknown_drop = None, None
        if not pickups:
            for m in re.finditer(r"\b(?:from|in|at|to|near|around)\s+([A-Z][A-Za-z]{2,})", text):
                cand = m.group(1)
                if cand.lower() in STOP_CAPS or cand.lower() in self.cat.car_alias:
                    continue
                role = self._role(text, m.start(1), bool(drops))
                fz = self._fuzzy_city(cand)
                if fz:
                    (drops if role == "drop" else pickups).append(fz)
                elif role == "drop":
                    unknown_drop = cand
                else:
                    unknown_pick = unknown_pick or cand
            if not pickups and not drops and not unknown_pick and pending == "pickup_city" and bare_ok:
                bare = text.strip(" .!?,")
                words = bare.split()
                if 1 <= len(words) <= 3 and all(re.fullmatch(r"[A-Za-z-]+", w) for w in words):
                    fz = self._fuzzy_city(bare) or next((self._fuzzy_city(w) for w in words if self._fuzzy_city(w)), None)
                    if fz:
                        pickups.append(fz)
                    else:
                        unknown_pick = bare.title()
        distinct = list(dict.fromkeys(pickups))
        if len(distinct) > 1:
            ent.ambiguous_cities = distinct
        elif distinct:
            ent.city = distinct[0]
        if drops or unknown_drop:
            d = drops[0] if drops else unknown_drop
            if not distinct or d != distinct[0]:
                ent.one_way = True
                ent.drop_city = d
        if not distinct and not ent.one_way and unknown_pick:
            ent.unknown_city = unknown_pick

    # ------------------------------------------------------------------ cars
    def _cars(self, text: str, ent: Entities) -> None:
        masked = self.neg_car_re.sub(" ", text)
        found = [self.cat.car_alias[m.group(1).lower()] for m in self.car_re.finditer(masked)]
        ent.car_types = list(dict.fromkeys(found))
        if not ent.car_types:
            m = UNSUPPORTED_VEHICLE.search(text)
            if m:
                ent.unsupported_vehicle = m.group(1).lower()

    # ------------------------------------------------------------------- age
    def _age(self, text: str, pending: Optional[str], bare_ok: bool, ent: Entities) -> None:
        low = text.lower()
        for rx in AGE_RES:
            m = rx.search(low)
            if m:
                ent.age = int(m.group(1))
                return
        if pending == "driver_age" and bare_ok:
            m = re.fullmatch(r"(?:i\s*am\s*|i'm\s*|age\s*:?\s*)?(\d{1,3})\s*(?:years?|yrs?)?\s*(?:old)?\s*[.!]?", low.strip())
            if m:
                ent.age = int(m.group(1))

    # ------------------------------------------------------------------ name
    @staticmethod
    def _clean_name(raw: str) -> Optional[str]:
        words = []
        for w in raw.split():
            if w.lower().strip(".,") in NAME_STOP:
                break
            words.append(w)
        if not words:
            return None
        name = " ".join(w if not w.islower() else w.capitalize() for w in words)
        return name if 2 <= len(name) <= 40 and not re.search(r"\d", name) else None

    def _name(self, text: str, pending: Optional[str], bare_ok: bool, ent: Entities) -> None:
        m = NAME_RE.search(text)
        if m:
            ent.name = self._clean_name(m.group(1))
            return
        if pending == "customer_name" and bare_ok:
            bare = NAME_PREFIX.sub("", text.strip(" .!?"))
            if re.fullmatch(r"[A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){0,3}", bare):
                low = bare.lower()
                if low not in self.cat.city_alias and low not in self.cat.car_alias:
                    ent.name = self._clean_name(bare)

    # ------------------------------------------------------------------ main
    def extract(self, text: str, pending: Optional[str], bare_ok: bool) -> Entities:
        ent = Entities()
        ent.booking_ids = ["CR-" + d for d in BOOKING_ID_RE.findall(text)]
        self._cities(text, pending, bare_ok, ent)
        self._cars(text, ent)
        self._age(text, pending, bare_ok, ent)
        self._name(text, pending, bare_ok, ent)
        return ent
