# Car Rental Assistant - Conversational AI, Assignment 1 (Phase I)

**Group 180** - Course S1-26_AIMLCZG521, BITS Pilani

| Member | Student ID | Owned module |
|---|---|---|
| Yashmun Sharma | 2025ab05132 | M1 - NLU: intents, entities, date parser (`carrental/nlu/`) |
| Neha Deb | 2025aa05864 | M2 - Dialogue manager and state (`dialogue_manager.py`, `state.py`) |
| Ramandeep Sharma | 2025aa05114 | M3 - Mock back end, business rules, data (`services/`, `rules.py`, `data/`) |
| Pratik Bhavsar | 2025ab05177 | M4 - Policy retrieval, NLG, CLI/API, evaluation (`knowledge/`, `nlg.py`, `cli.py`, `api.py`, `scripts/`) |

Group 180 - task-oriented assistant that books a **mock 24-hour hold** on a rental car.
A user states a goal in free text, is guided through the missing details, may change their mind,
and ends with a confirmed, verifiable booking ID - without the assistant inventing data or claiming
an action it did not perform.

* Pickup city, dates and car type are extracted from free text (several details per message).
* Availability is checked on a mock fleet; unavailable requests get real alternatives.
* Deposit / late-return / cancellation / fuel rules are answered from a sample policy with citations (BM25 retrieval).
* A hold is created **only after an explicit "yes"**; back-end failures are reported honestly.

No LLM, API key or internet connection is needed (see report section 6 for why).

## Setup (Python 3.10+; tested on 3.12 and 3.14)

```bash
git clone https://github.com/2025ab05177/car-rental-assistant-group180.git && cd car-rental-assistant-group180
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt                       # core app itself is stdlib-only
cp .env.example .env                                      # optional
```

## Run

```bash
# 1) interactive chat in the terminal (fix "today" so the dates in the report reproduce)
python -m carrental.cli --today 2026-12-05 --show-tools
#    commands inside the chat: /state  /reset  /outage on|off  /quit

# 2) HTTP API (POST /chat, GET /health, GET /state/{session_id})
CARRENTAL_TODAY=2026-12-05 uvicorn carrental.api:app --port 8000
curl -s localhost:8000/chat -H 'content-type: application/json' \
     -d '{"session_id":"demo","message":"I need a sedan in Hyderabad from 18 Dec to 21 Dec"}'

# 3) the five demo use cases (writes docs/transcripts.md)
python scripts/run_scenarios.py
```

## Test and evaluate

```bash
pytest -q                           # 37 tests (18 table-driven functional cases + unit tests)
python scripts/run_cases.py         # expected-vs-actual table -> docs/test_results.json
python scripts/evaluate.py          # metrics M1-M6 -> docs/evaluation.json
python scripts/make_figures.py      # architecture diagrams -> docs/figures/
```

## Repository layout

```
carrental/
  cli.py, api.py            interfaces (terminal chat, FastAPI)
  dialogue_manager.py       per-turn orchestration, corrections, confirmation, tool calls
  state.py                  DialogueState (slots, pending question, stage)
  nlu/                      intents.py (flags), entities.py (city/car/age/name/ID), dates.py (date parser + context resolution)
  rules.py                  validation, pricing, late-fee rule
  services/mock_backend.py  availability, quote, create_hold, get_booking (+ outage injection)
  knowledge/policy_retriever.py   BM25 retriever over data/policies.json
  nlg.py                    response templates
  demo_scenarios.py         the five use cases
data/                       catalog.json, seed_bookings.json, policies.json (all synthetic)
tests/  scripts/
docs/                       report PDF, transcripts, test results, evaluation metrics, figures
```

## Reproducibility

* Reference date fixed with `--today 2026-12-05` or `CARRENTAL_TODAY` (the seed bookings are in Dec 2026 - Jan 2027).
* Deterministic: no random numbers, no model, no network. Library versions: see `docs/evaluation.json` and `requirements*.txt`.
* Holds created by the CLI/API are saved in `runtime/holds.json` (git-ignored); delete it to reset booking IDs.

## Tag the Phase I submission

```bash
git add -A && git commit -m "Phase I submission" && git tag assignment-1 && git push --tags
```

## Scope and known limitations

Phase I covers the core workflow only. Cancellation/modification of existing bookings, pickup times,
one-way rentals, authentication and LLM-based understanding are Phase II items (see report, section 12).
