"""Command-line chat:  python -m carrental.cli [--today 2026-12-05] [--store runtime/holds.json]"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from .config import Clock, RUNTIME_DIR
from .data import Catalog
from .dialogue_manager import DialogueManager
from .services.mock_backend import MockBackend


def build_manager(today: str | None = None, store: str | None = None) -> DialogueManager:
    clock = Clock(date.fromisoformat(today) if today else None)
    catalog = Catalog()
    store_path = Path(store or os.getenv("CARRENTAL_STORE", RUNTIME_DIR / "holds.json"))
    return DialogueManager(backend=MockBackend(catalog, clock, store_path), catalog=catalog, clock=clock)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Car rental assistant (CLI)")
    ap.add_argument("--today", help="fix 'today' (YYYY-MM-DD) for reproducible runs")
    ap.add_argument("--store", help="JSON file where holds are saved")
    ap.add_argument("--show-tools", action="store_true", help="print back-end tool calls under each reply")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    bot = build_manager(args.today, args.store)
    print("Car Rental Assistant (type /quit to exit, /state, /reset, /outage on|off)\n")
    print("Bot:", "Hi! How can I help you rent a car today?\n")
    while True:
        try:
            line = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line == "/quit":
            return 0
        if line == "/state":
            print(bot.state.to_dict())
            continue
        if line == "/reset":
            bot.reset()
            print("(state cleared)")
            continue
        if line.startswith("/outage"):
            bot.backend.outage = line.endswith("on")
            print(f"(simulated outage {'ON' if bot.backend.outage else 'OFF'})")
            continue
        reply = bot.respond(line)
        print("\nBot:", reply, "\n")
        if args.show_tools:
            for t in bot.turn_tools:
                print("   [tool]", t)


if __name__ == "__main__":
    raise SystemExit(main())
