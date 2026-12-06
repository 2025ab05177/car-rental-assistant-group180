# Car Rental Assistant - Conversational AI, Assignment 1 (Phase I)

**Group 180** - Course S1-26_AIMLCZG521, BITS Pilani

A task-oriented conversational assistant for a self-drive car rental service: the user states a goal in
free text, is guided through the missing details (pickup city, dates, car type, driver age, name), can
change their mind, gets deposit and late-return rules from a sample policy, and finishes with a mock
24-hour hold - only after an explicit "yes". Synthetic data and mock back-end services only.

## Team and modules

| Member | Student ID | Owned module | Branch |
|---|---|---|---|
| Ramandeep Sharma | 2025aa05114 | M3 - Mock back end, business rules, data (`services/`, `rules.py`, `data/`) | `feature/m3-backend` |
| Yashmun Sharma | 2025ab05132 | M1 - NLU: intents, entities, date parser (`carrental/nlu/`) | `feature/m1-nlu` |
| Neha Deb | 2025aa05864 | M2 - Dialogue manager and state (`dialogue_manager.py`, `state.py`) | `feature/m2-dialogue-manager` |
| Pratik Bhavsar | 2025ab05177 | M4 - Policy retrieval, NLG, CLI/API, tests, evaluation (`knowledge/`, `nlg.py`, `cli.py`, `api.py`, `tests/`, `scripts/`) | `feature/m4-retrieval-api-tests` |

## Workflow

Each module is developed on its own feature branch and merged into `main` through a pull request,
in dependency order: back end (M3) -> NLU (M1) -> dialogue manager (M2) -> retrieval, interfaces and tests (M4).
Setup, run and test instructions are added to this README together with the interfaces (M4).

## Status

Project skeleton only: dependencies (`requirements*.txt`), test configuration and `.env.example`.
The core assistant will use only the Python standard library (Python 3.10+); FastAPI is optional for the HTTP API.
