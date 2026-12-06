"""Run the table-driven test cases and save expected/actual results to docs/test_results.json."""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from cases import CASES                                  # noqa: E402
from runner import check_case, run_case, _msg_replies   # noqa: E402
from carrental.config import Clock                      # noqa: E402
from carrental.data import Catalog                      # noqa: E402
from carrental.dialogue_manager import DialogueManager  # noqa: E402
from carrental.services.mock_backend import MockBackend  # noqa: E402

rows = []
with tempfile.TemporaryDirectory() as tmp:
    for i, case in enumerate(CASES):
        clock, cat = Clock(date(2026, 12, 5)), Catalog()
        bot = DialogueManager(MockBackend(cat, clock, Path(tmp) / f"{i}.json"), cat, clock=clock)
        replies = run_case(bot, case)
        problems = check_case(case, replies)
        real = _msg_replies(case, replies)
        idx = case["expect"][-1][0]
        wanted = [t for i, t in case["expect"] if i == idx]
        lines = [ln.strip() for ln in real[idx].split("\n") if any(w in ln for w in wanted)]
        actual = " | ".join(dict.fromkeys(lines)) if lines else real[idx].split("\n")[0]
        rows.append({"id": case["id"], "kind": case["kind"], "desc": case["desc"],
                     "input": [s for s in case["steps"] if isinstance(s, str)],
                     "expected": [t for _, t in case["expect"]],
                     "actual": actual[:260],
                     "result": "PASS" if not problems else "FAIL", "problems": problems})
(ROOT / "docs" / "test_results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
print(f"{sum(r['result']=='PASS' for r in rows)}/{len(rows)} cases passed")
