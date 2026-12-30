import pytest
from helpers import WEAKNESSES, cve

from good_enough.agreement import Share, pairs, same_answer, same_label
from good_enough.weakness import Types

TYPES = Types(("CWE-79", "CWE-787"), WEAKNESSES)


def test_only_two_clear_opinions_are_compared() -> None:
    found = pairs(
        [
            cve(1, a="CWE-122", b="CWE-787"),
            cve(2, b="CWE-79", a="CWE-79"),
            cve(3, a="CWE-79", b="CWE-787"),
            cve(4, a="CWE-79"),
            cve(5, a="CWE-79", b="CWE-79", c="CWE-79"),
            cve(6, a="CWE-79", b="CWE-79 CWE-89"),
            cve(7, a="CWE-79", b="CWE-20"),
        ],
        TYPES,
    )
    assert [p.id[-1] for p in found] == ["1", "2", "3"]
    assert same_label(found) == Share(1, 3)
    assert same_answer(found, TYPES) == Share(2, 3)


def test_the_interval_matches_a_published_example() -> None:
    # Newcombe 1998, table I: 81 of 263, Wilson without continuity correction.
    low, high = Share(81, 263).interval
    assert low == pytest.approx(0.2553, abs=1e-4)
    assert high == pytest.approx(0.3662, abs=1e-4)
    assert Share(5, 5).interval[1] == pytest.approx(1)
