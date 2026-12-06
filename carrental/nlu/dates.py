"""Rule-based date understanding (Indian day-first formats, relative dates, durations).

Output is a list of date *mentions* with a role cue (pickup / return / none), a duration
("for 3 days") and an extension ("extend by 2 days"). `resolve_dates` maps mentions to
the `start_date` / `end_date` slots using the dialogue context.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
          "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
          "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
          "sept": 9, "oct": 10, "nov": 11, "dec": 12}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4,
            "saturday": 5, "sunday": 6, "mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3,
            "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}
NUMWORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
            "seven": 7, "eight": 8, "nine": 9, "ten": 10}

MON = "|".join(sorted(MONTHS, key=len, reverse=True))
WDS = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
NUM = r"\d{1,2}|" + "|".join(sorted(NUMWORDS, key=len, reverse=True))
ORD = r"(?:st|nd|rd|th)?"

EXT_RE1 = re.compile(rf"\b(?:extend(?:ed|ing)?(?:\s+(?:it|the\s+rental|my\s+rental|the\s+booking))?(?:\s+by)?|add(?:\s+another)?|plus|another)\s+(?:({NUM})\s+)?(?:more\s+|extra\s+|additional\s+)?days?\b")
EXT_RE2 = re.compile(rf"\b({NUM})\s+(?:more|extra|additional)\s+days?\b")
SHORT_RE = re.compile(rf"\b(?:shorten|reduce|cut|trim)(?:\s+(?:it|the\s+rental))?(?:\s+by)?\s+({NUM})\s+days?\b")
DUR_RE = re.compile(rf"\b(?:for\s+)?({NUM})[\s-]*(days?|nights?|weeks?)\b")
RANGE_RE = re.compile(rf"\b(\d{{1,2}}){ORD}\s*(?:to|-|till|until|through|thru)\s*(\d{{1,2}}){ORD}\s*(?:of\s+)?({MON})\b\.?(?:\s*,?\s*(\d{{4}}))?")
ISO_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
SLASH_RE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?\b")
DMY_RE = re.compile(rf"\b(\d{{1,2}}){ORD}\s*(?:of\s+)?({MON})\b\.?(?:\s*,?\s*(\d{{4}}))?")
MDY_RE = re.compile(rf"\b({MON})\b\.?\s*(\d{{1,2}}){ORD}\b(?:\s*,?\s*(\d{{4}}))?")
REL_RE = re.compile(r"\b(day\s+after\s+tomorrow|tomorrow|today|tonight)\b")
WD_RE = re.compile(rf"\b(?:(next|this|coming)\s+)?({WDS})\b")

NOUN_START = r"(?:pick[\s-]?up|collect(?:ion)?|start(?:ing)?|begin(?:ning)?|arriv\w+)"
NOUN_END = r"(?:return(?:ing)?|drop[\s-]?off|drop|end(?:ing)?|give\s+back|hand\s*back)"
POST_CUE_RE = re.compile(rf"^\s*(?:as\s+|for\s+|is\s+)?(?:the\s+)?({NOUN_START}|{NOUN_END})\b")


@dataclass
class DateMention:
    value: date
    start: int
    end: int
    cue: Optional[str] = None      # "start" | "end" | None
    weekday: bool = False          # given as a weekday name (rolls to the following week if needed)


@dataclass
class DateParse:
    mentions: list = field(default_factory=list)
    duration_days: Optional[int] = None
    extend_days: Optional[int] = None
    invalid: list = field(default_factory=list)


@dataclass
class DateResolution:
    updates: dict = field(default_factory=dict)   # {"start_date": date, "end_date": date}
    ambiguous: Optional[date] = None
    duration_days: Optional[int] = None
    extend_days: Optional[int] = None
    invalid: list = field(default_factory=list)


def _num(token: Optional[str]) -> int:
    if token is None:
        return 1
    return int(token) if token.isdigit() else NUMWORDS[token]


def _build(day: int, month: int, year: Optional[int], today: date) -> Optional[date]:
    """Build a date; a missing year means 'next occurrence' (this year, else next year)."""
    try:
        if year is not None:
            if year < 100:
                year += 2000
            return date(year, month, day)
        d = date(today.year, month, day)
        if d < today:
            d = date(today.year + 1, month, day)
        return d
    except ValueError:
        return None


def _cue(t: str, m_start: int, m_end: int, prev_end: int) -> Optional[str]:
    window = t[max(0, m_start - 30, prev_end):m_start]
    best, best_pos = None, -1
    for kind, pat in (("start", NOUN_START), ("end", NOUN_END)):
        for mm in re.finditer(pat, window):
            if mm.end() > best_pos:
                best, best_pos = kind, mm.end()
    if best:
        return best
    tail = window[-12:]
    if re.search(r"\bfrom\s*(?:the\s*)?$", tail):
        return "start"
    if re.search(r"\b(?:to|till|until|through|thru|by)\s*(?:the\s*)?$", tail):
        return "end"
    post = POST_CUE_RE.match(t[m_end:m_end + 25])
    if post:
        return "start" if re.match(NOUN_START, post.group(1)) else "end"
    return None


def parse_dates(text: str, today: date) -> DateParse:
    t = text.lower().replace("\u2013", "-").replace("\u2014", "-")
    work = t
    out = DateParse()
    found: list[DateMention] = []

    def blank(m: re.Match) -> None:
        nonlocal work
        work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]

    # --- durations / extensions first, so "one more day" is not read as a date --------
    for rx, sign in ((SHORT_RE, -1), (EXT_RE1, 1), (EXT_RE2, 1)):
        m = rx.search(work)
        if m:
            out.extend_days = sign * _num(m.group(1))
            blank(m)
            break
    m = DUR_RE.search(work)
    if m and out.extend_days is None:
        n = _num(m.group(1))
        out.duration_days = n * 7 if m.group(2).startswith("week") else n
        blank(m)

    def add(value: Optional[date], s: int, e: int, raw: str, cue: Optional[str] = None, weekday: bool = False) -> None:
        if value is None:
            out.invalid.append(raw.strip())
        else:
            found.append(DateMention(value, s, e, cue, weekday))

    # --- "15 to 18 Dec" shorthand ------------------------------------------------------
    for m in list(RANGE_RE.finditer(work)):
        mon, yr = MONTHS[m.group(3)], (int(m.group(4)) if m.group(4) else None)
        add(_build(int(m.group(1)), mon, yr, today), m.start(1), m.end(1), m.group(0), "start")
        add(_build(int(m.group(2)), mon, yr, today), m.start(2), m.end(), m.group(0), "end")
        blank(m)
    for m in list(ISO_RE.finditer(work)):
        add(_build(int(m.group(3)), int(m.group(2)), int(m.group(1)), today), m.start(), m.end(), m.group(0))
        blank(m)
    for m in list(SLASH_RE.finditer(work)):
        d_, mo = int(m.group(1)), int(m.group(2))
        if not 1 <= mo <= 12:
            continue
        yr = int(m.group(3)) if m.group(3) else None
        add(_build(d_, mo, yr, today), m.start(), m.end(), m.group(0))
        blank(m)
    for m in list(DMY_RE.finditer(work)):
        add(_build(int(m.group(1)), MONTHS[m.group(2)], int(m.group(3)) if m.group(3) else None, today),
            m.start(), m.end(), m.group(0))
        blank(m)
    for m in list(MDY_RE.finditer(work)):
        add(_build(int(m.group(2)), MONTHS[m.group(1)], int(m.group(3)) if m.group(3) else None, today),
            m.start(), m.end(), m.group(0))
        blank(m)
    for m in list(REL_RE.finditer(work)):
        word = re.sub(r"\s+", " ", m.group(1))
        delta = {"today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2}[word]
        add(today + timedelta(days=delta), m.start(), m.end(), m.group(0))
        blank(m)
    for m in list(WD_RE.finditer(work)):
        ahead = (WEEKDAYS[m.group(2)] - today.weekday()) % 7 or 7
        add(today + timedelta(days=ahead), m.start(), m.end(), m.group(0), weekday=True)
        blank(m)

    found.sort(key=lambda x: x.start)
    for i in range(1, len(found)):      # "Friday to Sunday": the second weekday is the one after the first
        while found[i].weekday and found[i].value <= found[i - 1].value:
            found[i].value += timedelta(days=7)
    prev_end = 0
    for men in found:
        if men.cue is None:
            men.cue = _cue(t, men.start, men.end, prev_end)
        prev_end = men.end
    out.mentions = found
    return out


def resolve_dates(dp: DateParse, pending: Optional[str], start: Optional[date], end: Optional[date],
                  ambiguous: Optional[date], text: str) -> DateResolution:
    """Map date mentions onto start_date / end_date using the dialogue context."""
    res = DateResolution(duration_days=dp.duration_days, extend_days=dp.extend_days, invalid=list(dp.invalid))
    slot = {"start": "start_date", "end": "end_date"}
    uncued = []
    for m in dp.mentions:
        if m.cue:
            res.updates[slot[m.cue]] = m.value
        else:
            uncued.append(m)

    # answer to "is <date> your pickup or return date?"
    if ambiguous and not dp.mentions:
        low = text.lower()
        if re.search(NOUN_START, low) and not re.search(NOUN_END, low):
            res.updates["start_date"] = ambiguous
        elif re.search(NOUN_END, low) and not re.search(NOUN_START, low):
            res.updates["end_date"] = ambiguous
        return res

    free = [s for s in ("start_date", "end_date") if s not in res.updates]
    if len(uncued) >= 2:
        for m, s in zip(uncued, free):
            res.updates[s] = m.value
    elif len(uncued) == 1 and free:
        m = uncued[0]
        if pending in free:
            res.updates[pending] = m.value
        elif pending == "dates" or len(free) == 1:
            res.updates[free[0]] = m.value
        elif start is None and end is None:
            res.updates["start_date"] = m.value
        elif start is not None and end is None:
            res.updates["end_date"] = m.value
        elif start is None and end is not None:
            res.updates["start_date"] = m.value
        else:
            res.ambiguous = m.value          # both known, no cue: ask the user
    return res
