import pytest

from cases import CASES
from runner import check_case, run_case


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case, bot):
    replies = run_case(bot, case)
    assert check_case(case, replies) == []
