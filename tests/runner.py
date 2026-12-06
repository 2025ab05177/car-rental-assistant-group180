"""Executes a table-driven case and returns the per-turn replies."""
from __future__ import annotations


def run_case(bot, case) -> list[str]:
    replies = []
    for step in case["steps"]:
        if isinstance(step, tuple):
            bot.backend.outage = step[1]
            replies.append("<control>")
        else:
            replies.append(bot.respond(step))
    return replies


def _msg_replies(case, replies):
    """Index only the real user turns (controls excluded) so expectations stay readable."""
    return [r for r, s in zip(replies, case["steps"]) if not isinstance(s, tuple)]


def check_case(case, replies) -> list[str]:
    real = _msg_replies(case, replies)
    problems = []
    for idx, text in case["expect"]:
        if text not in real[idx]:
            problems.append(f"turn {idx}: expected {text!r}")
    for idx, text in case.get("absent", []):
        if text in real[idx]:
            problems.append(f"turn {idx}: must not contain {text!r}")
    return problems
