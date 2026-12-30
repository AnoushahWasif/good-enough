import pytest
from helpers import WEAKNESSES, cve

from good_enough.questions import Question, Seen, ask, label, pick
from good_enough.weakness import Types

TYPES = Types(("CWE-79", "CWE-787"), WEAKNESSES)


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        ({"a": "CWE-79"}, "CWE-79"),
        ({"a": "CWE-79", "b": "CWE-79"}, "CWE-79"),
        ({"a": "CWE-79", "b": "CWE-89"}, None),
        ({"a": "CWE-79 CWE-89"}, None),
        ({"a": "CWE-20"}, None),
        ({"a": "CWE-55555"}, None),
        ({}, None),
    ],
)
def test_only_one_clear_label_counts(labels: dict[str, str], expected: str | None) -> None:
    assert label(cve(1, **labels), WEAKNESSES) == expected


def test_a_question() -> None:
    question = ask(cve(1, "Basic XSS in a form", a="CWE-80"), TYPES)
    assert question is not None
    assert (question.answer, question.cwe, question.named) == ("CWE-79", "CWE-80", True)


def test_only_the_right_name_gives_the_answer_away() -> None:
    question = ask(cve(1, "XSS filter with an out-of-bounds read", a="CWE-122"), TYPES)
    assert question is not None
    assert not question.named


def test_a_text_with_the_label_in_it_is_not_a_question() -> None:
    assert ask(cve(1, "A bug (CWE-79).", a="CWE-79"), TYPES) is None


def questions(*texts: str) -> list[Question]:
    return [Question(f"CVE-{i}", "", "", t, "", "", False) for i, t in enumerate(texts)]


EXCEL = "Heap overflow in Office Excel 2019 allows an attacker to execute code locally"
WORD = "Heap overflow in Office Word 2024 allows an attacker to execute code locally"
OTHERS = ("SQL injection in a shop", "The router accepts any password", "A crash on empty input")


def test_near_copies_are_asked_once() -> None:
    picked = pick(questions(EXCEL, WORD, *OTHERS), 4, "s", Seen())
    assert len({q.text for q in picked} & {EXCEL, WORD}) == 1


def test_a_copy_of_an_earlier_set_is_not_asked() -> None:
    picked = pick(questions(WORD, *OTHERS), 3, "s", Seen([EXCEL]))
    assert {q.text for q in picked} == set(OTHERS)


def test_the_sample_depends_on_the_seed_and_not_on_the_order() -> None:
    many = questions(*(" ".join(chr(97 + i) * n for n in range(1, 9)) for i in range(20)))
    first = pick(many, 5, "s", Seen())
    assert first == pick(many[::-1], 5, "s", Seen())
    assert first != pick(many, 5, "t", Seen())


def test_too_few_questions_is_an_error() -> None:
    with pytest.raises(ValueError, match="only 1 different"):
        pick(questions(EXCEL, WORD), 2, "s", Seen())


def test_texts_without_words() -> None:
    seen = Seen(["漏洞"])
    assert "2026" in seen
    assert "漏洞 found" not in seen
