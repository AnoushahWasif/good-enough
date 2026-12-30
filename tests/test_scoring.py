from pathlib import Path

import pytest

from good_enough import dataset, prompt
from good_enough.agreement import Share
from good_enough.questions import Question
from good_enough.runner import Answer
from good_enough.scoring import read, score

TYPES = dataset.load_types(Path(__file__).parent.parent / "data")


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        (" sql Injection.\n", "CWE-89"),
        ("- Use-After-Free", "CWE-416"),
        ("XSS", "CWE-79"),
        ("CSRF", "CWE-352"),
        ("Stack-based Buffer Overflow", "CWE-787"),
        ("other", "other"),
        # Real types that aren't in the list.
        ("Divide By Zero", "other"),
        ("Memory Leak", "other"),
        ("IDOR", "CWE-863"),
        ("Insecure Direct Object Reference", "CWE-863"),
        ("Buffer Overflow", None),
        ("It is SQL injection", None),
        ("SQL injection, code injection", None),
        ("CWE-89", None),
        ("", None),
    ],
)
def test_reading_an_answer(text: str, answer: str | None) -> None:
    assert read(text, TYPES) == answer


def test_every_choice_can_be_read() -> None:
    assert {read(name, TYPES) for name in prompt.CHOICES} == {*TYPES.ids, "other"}


def question(number: int, answer: str, named: bool) -> Question:
    return Question(f"CVE-{number}", "", "", "", "", answer, named)


def test_a_score() -> None:
    questions = [
        question(1, "CWE-79", True),
        question(2, "CWE-89", False),
        question(3, "other", False),
    ]
    replies = [(3, "I am not sure", 9.0), (1, "XSS", 1.0), (2, "SQL injection", 2.0)]
    answers = [Answer(f"CVE-{n}", text, None, 1, 1, seconds) for n, text, seconds in replies]
    result = score(answers, questions, TYPES)
    assert result.right == Share(2, 3)
    assert result.right_when_not_named == Share(1, 2)
    assert (result.unreadable, result.median_seconds) == (1, 2.0)
    with pytest.raises(ValueError, match="1 questions have no answer"):
        score(answers[1:], questions, TYPES)
