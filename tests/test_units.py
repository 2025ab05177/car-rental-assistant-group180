"""Unit tests for NLU, rules, retriever and back end."""
from datetime import date

import pytest

from carrental import rules
from carrental.knowledge.policy_retriever import PolicyRetriever
from carrental.nlu.dates import parse_dates, resolve_dates
from carrental.services.mock_backend import ServiceError, UnavailableError

TODAY = date(2026, 12, 5)


def test_date_range_with_cues():
    dp = parse_dates("pick up on 2 Jan and return on 5 Jan", TODAY)
    assert [(m.value, m.cue) for m in dp.mentions] == [(date(2027, 1, 2), "start"), (date(2027, 1, 5), "end")]


def test_relative_and_weekday_dates():
    assert parse_dates("tomorrow", TODAY).mentions[0].value == date(2026, 12, 6)
    assert parse_dates("Friday", TODAY).mentions[0].value == date(2026, 12, 11)


def test_date_weekday_range_rolls_second_weekday_forward():
    dp = parse_dates("Friday to Sunday", TODAY)
    assert [m.value for m in dp.mentions] == [date(2026, 12, 11), date(2026, 12, 13)]


def test_invalid_calendar_date_flagged():
    assert parse_dates("31 Feb", TODAY).invalid == ["31 feb"]


def test_duration_and_extension():
    assert parse_dates("for 3 days from tomorrow", TODAY).duration_days == 3
    assert parse_dates("extend by 2 days", TODAY).extend_days == 2


def test_single_uncued_date_is_ambiguous_when_both_dates_known():
    dp = parse_dates("make it Friday instead", TODAY)
    res = resolve_dates(dp, None, date(2026, 12, 7), date(2026, 12, 10), None, "make it Friday instead")
    assert res.ambiguous == date(2026, 12, 11) and not res.updates


def test_late_fee_rule():
    assert rules.late_fee(2200, 45) == 0
    assert rules.late_fee(2200, 120) == 550          # 1 started hour after grace = 25%
    assert rules.late_fee(2200, 600) == 2200         # capped at one day


def test_quote_matches_gst():
    q = rules.price_quote(2200, 8000, date(2026, 12, 18), date(2026, 12, 21))
    assert (q["subtotal"], q["gst"], q["total"]) == (6600, 1188, 7788)


def test_retriever_top_section_and_rejection():
    r = PolicyRetriever()
    assert r.search("what documents do I need")[0]["id"] == "P1"
    assert r.search("how many km per day")[0]["id"] == "P5"
    assert r.search("do you allow pets") == []


def test_policy_text_mirrors_config_constants():
    import json
    from carrental import config as C
    from carrental.config import DATA_DIR
    text = " ".join(s["text"] for s in json.loads((DATA_DIR / "policies.json").read_text())["sections"])
    for needle in (f"{C.MIN_DRIVER_AGE} years", f"{C.MAX_DRIVER_AGE}", f"{C.LATE_GRACE_MINUTES}-minute",
                   f"{C.LATE_HOURLY_PCT}%", f"{C.HOLD_HOURS} hours", f"{C.MAX_RENTAL_DAYS} days", f"{C.MAX_ADVANCE_DAYS} days"):
        assert needle in text, needle


def test_backend_availability_overlap_rules(bot):
    b = bot.backend
    # Hyderabad sedans are fully booked 12-16 Dec; a booking that starts on the 16th is free.
    assert not b.lookup_availability("Hyderabad", "Sedan", date(2026, 12, 12), date(2026, 12, 15))["available"]
    assert b.lookup_availability("Hyderabad", "Sedan", date(2026, 12, 16), date(2026, 12, 18))["available"]


def test_backend_outage_and_double_booking(bot):
    b = bot.backend
    b.outage = True
    with pytest.raises(ServiceError):
        b.lookup_availability("Pune", "Sedan", date(2026, 12, 10), date(2026, 12, 11))
    b.outage = False
    for i in range(3):                                  # Pune has 3 sedans
        b.create_hold("Pune", "Sedan", date(2026, 12, 10), date(2026, 12, 11), f"User {i}", 30)
    with pytest.raises(UnavailableError):
        b.create_hold("Pune", "Sedan", date(2026, 12, 10), date(2026, 12, 11), "User X", 30)


def test_hold_expires_after_24_hours(make_bot):
    from datetime import timedelta
    bot = make_bot()
    rec = bot.backend.create_hold("Goa", "Sedan", date(2026, 12, 10), date(2026, 12, 12), "Test User", 30)
    assert bot.backend.get_booking(rec["id"])["status"] == "HOLD"
    bot.clock._fixed = date(2026, 12, 7)               # two days later
    assert bot.backend.get_booking(rec["id"])["status"] == "EXPIRED"
    assert bot.backend._free_units("Goa", "Sedan", date(2026, 12, 10), date(2026, 12, 12))[1] == 3


def test_no_ungrounded_booking_claims(bot):
    """The bot may only say a booking is placed when the back end really holds that ID."""
    import re
    for text in ["I need a sedan in Hyderabad from 18 Dec to 21 Dec", "28", "Rahul Verma", "yes"]:
        reply = bot.respond(text)
        for bid in re.findall(r"CR-\d{6}", reply):
            assert bot.backend.get_booking(bid) is not None
    assert "Booking ID" in reply


def test_state_persists_across_turns_and_start_over(bot):
    bot.respond("sedan in Goa")
    assert bot.state.pickup_city == "Goa" and bot.state.car_type == "Sedan"
    bot.respond("start over")
    assert bot.state.pickup_city is None


def test_yes_with_new_info_is_a_correction_not_a_confirmation(bot):
    bot.respond("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar")
    assert bot.state.stage == "awaiting_confirmation"
    reply = bot.respond("yes but make it an SUV")
    assert bot.state.stage == "awaiting_confirmation" and "Booking ID" not in reply and bot.state.car_type == "SUV"


def test_booking_persisted_and_visible_after_restart(make_bot, tmp_path):
    bot = make_bot()
    for t in ["sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "yes"]:
        bot.respond(t)
    bot2 = make_bot()                                   # new process, same store file
    assert "status HOLD" in bot2.respond("status of CR-100001")


def test_api_chat_roundtrip():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from carrental.api import create_app
    client = TestClient(create_app(today="2026-12-05", store=None))
    assert client.get("/health").json() == {"status": "ok"}
    r = client.post("/chat", json={"session_id": "s1", "message": "I need a sedan in Pune from 10 Dec to 12 Dec"})
    assert r.status_code == 200 and "How old is the driver" in r.json()["reply"]
    r2 = client.post("/chat", json={"session_id": "s1", "message": "30"})
    assert "What name should the hold" in r2.json()["reply"]


def test_policy_question_does_not_answer_pending_date_ambiguity(bot):
    bot.respond("SUV in Mumbai from 11 Dec to 13 Dec")
    bot.respond("make it Saturday instead")
    assert bot.state.ambiguous_date == date(2026, 12, 12)
    reply = bot.respond("what about late return?")
    assert "Late return" in reply
    assert bot.state.end_date == date(2026, 12, 13) and bot.state.ambiguous_date == date(2026, 12, 12)
    bot.respond("return date")
    assert bot.state.end_date == date(2026, 12, 12)
