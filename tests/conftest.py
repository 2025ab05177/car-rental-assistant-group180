import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from carrental.config import Clock                      # noqa: E402
from carrental.data import Catalog                      # noqa: E402
from carrental.dialogue_manager import DialogueManager  # noqa: E402
from carrental.services.mock_backend import MockBackend  # noqa: E402

TODAY = date(2026, 12, 5)


@pytest.fixture
def make_bot(tmp_path):
    def _make():
        clock, cat = Clock(TODAY), Catalog()
        return DialogueManager(MockBackend(cat, clock, tmp_path / "holds.json"), cat, clock=clock)
    return _make


@pytest.fixture
def bot(make_bot):
    return make_bot()
