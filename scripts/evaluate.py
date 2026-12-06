"""Quantitative evaluation (reproducible, today fixed to 2026-12-05).

Metrics: task success on the five use cases, slot-extraction accuracy, correction handling,
policy-retrieval top-1 accuracy and rejection rate, grounding violations, per-turn latency.
Writes docs/evaluation.json and prints a summary.
"""
from __future__ import annotations

import json
import platform
import re
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from carrental.config import Clock                      # noqa: E402
from carrental.data import Catalog                      # noqa: E402
from carrental.demo_scenarios import SCENARIOS          # noqa: E402
from carrental.dialogue_manager import DialogueManager  # noqa: E402
from carrental.knowledge.policy_retriever import PolicyRetriever  # noqa: E402
from carrental.nlu import NLU                           # noqa: E402
from carrental.services.mock_backend import MockBackend  # noqa: E402
from carrental.state import DialogueState               # noqa: E402
from run_scenarios import run_scenario                  # noqa: E402

TODAY = date(2026, 12, 5)

# (utterance, pending slot, gold) - gold keys: city, start, end, car, age, name
NLU_SET = [
    ("I need a sedan in Hyderabad from 18 Dec to 21 Dec", None, dict(city="Hyderabad", start="2026-12-18", end="2026-12-21", car="Sedan")),
    ("book an SUV in Goa 22-26 December", None, dict(city="Goa", start="2026-12-22", end="2026-12-26", car="SUV")),
    ("Need a hatchback in Bangalore tomorrow for 3 days", None, dict(city="Bengaluru", start="2026-12-06", end="2026-12-09", car="Hatchback")),
    ("pickup in Mumbai on 2026-12-10 and return on 2026-12-14", None, dict(city="Mumbai", start="2026-12-10", end="2026-12-14")),
    ("Looking for a 7 seater in Chennai from 15/12 to 18/12", None, dict(city="Chennai", start="2026-12-15", end="2026-12-18", car="MPV")),
    ("luxury car in Delhi, I am 41", None, dict(city="Delhi", car="Luxury", age=41)),
    ("I'm 28 years old", None, dict(age=28)),
    ("my name is Ravi Kumar", None, dict(name="Ravi Kumar")),
    ("name is priya nair and I'm 35", None, dict(name="Priya Nair", age=35)),
    ("Goa", "pickup_city", dict(city="Goa")),
    ("hydrabad", "pickup_city", dict(city="Hyderabad")),
    ("Sedan please", "car_type", dict(car="Sedan")),
    ("a small car would do", "car_type", dict(car="Hatchback")),
    ("27", "driver_age", dict(age=27)),
    ("Anita Sharma", "customer_name", dict(name="Anita Sharma")),
    ("18 Dec to 21 Dec", "dates", dict(start="2026-12-18", end="2026-12-21")),
    ("21st December", "end_date", dict(end="2026-12-21")),
    ("rent a car in Pune from Friday to Sunday", None, dict(city="Pune", start="2026-12-11", end="2026-12-13")),
    ("pick up on 3 Jan and return on 6 Jan in Delhi", None, dict(city="Delhi", start="2027-01-03", end="2027-01-06")),
    ("Innova in Goa", None, dict(city="Goa", car="MPV")),
    ("sedan instead of SUV in Pune", None, dict(city="Pune", car="Sedan")),
    ("hire a premium car in Mumbai", None, dict(city="Mumbai", car="Luxury")),
    ("I want a car in Madras from 20 Dec till 23 Dec", None, dict(city="Chennai", start="2026-12-20", end="2026-12-23")),
    ("Delhi sedan from 1 Jan to 4 Jan 2027", None, dict(city="Delhi", car="Sedan", start="2027-01-01", end="2027-01-04")),
    ("pickup 7 Dec return 9 Dec hatchback in Goa", None, dict(city="Goa", car="Hatchback", start="2026-12-07", end="2026-12-09")),
    ("I'm 33, name is Sam Joseph", None, dict(age=33, name="Sam Joseph")),
    ("book a minivan in Bengaluru", None, dict(city="Bengaluru", car="MPV")),
    ("North Goa, 10 Dec to 12 Dec, economy car", None, dict(city="Goa", start="2026-12-10", end="2026-12-12", car="Hatchback")),
    ("tomorrow to day after tomorrow in Hyderabad", None, dict(city="Hyderabad", start="2026-12-06", end="2026-12-07")),
    ("age 52", None, dict(age=52)),
]
POLICY_SET = [
    ("What documents do I need at pickup?", "P1"), ("what is the minimum age to drive", "P1"),
    ("Is the security deposit refundable?", "P2"), ("how much deposit for an SUV", "P2"),
    ("What happens if I return the car late?", "P3"), ("is there a grace period", "P3"),
    ("Can I cancel my booking?", "P4"), ("how long does a hold last", "P4"),
    ("what is the fuel policy", "P5"), ("how many km per day are free", "P5"),
    ("what is the maximum rental duration", "P6"), ("can I do a one-way rental", "P6"),
]
REJECT_SET = ["do you allow pets in the car", "can I take the car abroad", "do you provide child seats",
              "what is the wifi password", "is GPS included"]
CORRECTIONS = [  # (opening message, correction, predicate on bot.state)
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "make it an SUV", lambda s: s.car_type == "SUV"),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "change return to 14 Dec", lambda s: s.end_date == date(2026, 12, 14)),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "pickup 9 Dec instead", lambda s: s.start_date == date(2026, 12, 9)),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "actually Mumbai", lambda s: s.pickup_city == "Mumbai"),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "extend by 2 days", lambda s: s.end_date == date(2026, 12, 14)),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "my name is Ravi Verma", lambda s: s.customer_name == "Ravi Verma"),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "I'm 45", lambda s: s.driver_age == 45),
    ("sedan in Delhi from 10 Dec to 12 Dec, I'm 30, name is Ravi Kumar", "return on 15 Dec", lambda s: s.end_date == date(2026, 12, 15)),
]


def fresh_bot(store=None):
    clock, cat = Clock(TODAY), Catalog()
    return DialogueManager(MockBackend(cat, clock, store), cat, clock=clock)


def main() -> None:
    cat, clock = Catalog(), Clock(TODAY)
    nlu = NLU(cat, clock)
    report: dict = {"environment": {"python": platform.python_version(), "platform": platform.platform(),
                                    "reference_date": TODAY.isoformat(), "models": "none (rule-based NLU, BM25 retrieval)"}}

    # M1 task success + M5 grounding ------------------------------------------------------
    ok, violations = 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, sc in enumerate(SCENARIOS):
            res = run_scenario(sc, Path(tmp) / f"h{i}.json")
            stage = res["final_state"]["stage"]
            ok += stage in ("completed", "collecting") and (sc["id"] in ("UC4",) or stage == "completed")
            bot_for_check = fresh_bot(Path(tmp) / f"h{i}.json")
            for t in res["turns"]:
                if "bot" in t:
                    claims_done = "your hold is placed" in t["bot"]
                    made = any("create_hold" in x and "SERVICE ERROR" not in x and "UNAVAILABLE" not in x for x in t["tools"])
                    ids_ok = "couldn't find a booking" in t["bot"] or all(bot_for_check.backend.get_booking(b) for b in re.findall(r"CR-\d{6}", t["bot"]))
                    violations += int(claims_done != made or not ids_ok)
    report["M1_task_success"] = {"completed": int(ok), "total": len(SCENARIOS)}
    report["M5_grounding_violations"] = violations

    # M2 slot extraction ------------------------------------------------------------------
    fields_total = fields_ok = utt_ok = 0
    failures = []
    for text, pending, gold in NLU_SET:
        st = DialogueState(pending=pending)
        r = nlu.analyze(text, st)
        got = dict(city=r.entities.city, car=(r.entities.car_types or [None])[0], age=r.entities.age, name=r.entities.name,
                   start=(r.dates.updates.get("start_date").isoformat() if "start_date" in r.dates.updates else None),
                   end=(r.dates.updates.get("end_date").isoformat() if "end_date" in r.dates.updates else None))
        if r.dates.duration_days and "start" in gold and "end" in gold and got["start"] and not got["end"]:
            from datetime import timedelta
            got["end"] = (date.fromisoformat(got["start"]) + timedelta(days=r.dates.duration_days)).isoformat()
        good = True
        for k, v in gold.items():
            fields_total += 1
            if got.get(k) == v:
                fields_ok += 1
            else:
                good = False
                failures.append({"utterance": text, "field": k, "expected": v, "got": got.get(k)})
        utt_ok += good
    report["M2_slot_extraction"] = {"utterances": len(NLU_SET), "utterance_exact": utt_ok,
                                    "fields_total": fields_total, "fields_correct": fields_ok,
                                    "field_accuracy": round(fields_ok / fields_total, 3), "failures": failures}

    # M3 retrieval ------------------------------------------------------------------------
    ret = PolicyRetriever()
    top1 = sum(1 for q, gold in POLICY_SET if ret.search(q) and ret.search(q)[0]["id"] == gold)
    rejected = sum(1 for q in REJECT_SET if not ret.search(q))
    report["M3_policy_retrieval"] = {"top1_correct": top1, "queries": len(POLICY_SET),
                                     "top1_accuracy": round(top1 / len(POLICY_SET), 3),
                                     "out_of_policy_rejected": rejected, "out_of_policy_total": len(REJECT_SET)}

    # M4 corrections ----------------------------------------------------------------------
    good = 0
    for opening, corr, pred in CORRECTIONS:
        b = fresh_bot()
        b.respond(opening)
        b.respond(corr)
        good += bool(pred(b.state)) and b.state.stage == "awaiting_confirmation"
    report["M4_correction_handling"] = {"correct": good, "total": len(CORRECTIONS)}

    # M6 latency (5 repetitions x full UC1..UC3 conversations) ----------------------------------
    lat = []
    for _ in range(5):
        for sc in SCENARIOS[:3]:
            b = fresh_bot()
            for step in sc["steps"]:
                t0 = time.perf_counter()
                b.respond(step)
                lat.append((time.perf_counter() - t0) * 1000)
    lat.sort()
    report["M6_latency_ms"] = {"turns": len(lat), "mean": round(statistics.mean(lat), 2),
                               "p95": round(lat[int(0.95 * len(lat)) - 1], 2), "max": round(max(lat), 2)}

    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "evaluation.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
