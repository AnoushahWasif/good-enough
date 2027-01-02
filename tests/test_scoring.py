from pathlib import Path

import pytest

from good_enough import cli, dataset, prompt, runner
from good_enough.agreement import Share
from good_enough.questions import Question, Seen
from good_enough.runner import Answer
from good_enough.scoring import chance_of_luck, marks, read, score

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
        ("other (none of the above)", "other"),
        ("Stored Cross-Site Scripting", "CWE-79"),
        ("heap use-after-free", "CWE-416"),
        ("It is a missing authentication problem.", "CWE-306"),
        ("heap-based buffer over-read", "CWE-125"),
        ("a buffer overflow in the heap", None),
        ("missing authentication, then SQL injection", None),
        ("not SQL injection", None),
        ("SQL injection or other", None),
        ("no limit on resource use", "CWE-770"),
        ("another thing", None),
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


@pytest.mark.parametrize(
    ("only_one", "only_other", "both", "expected"),
    [
        (0, 0, 9, 1.0),
        (5, 5, 0, 1.0),
        (10, 0, 90, 2 / 2**10),
        (0, 10, 5, 2 / 2**10),
        (8, 2, 0, 2 * (45 + 10 + 1) / 2**10),
    ],
)
def test_the_chance_of_luck(only_one: int, only_other: int, both: int, expected: float) -> None:
    pairs = [(True, False)] * only_one + [(False, True)] * only_other + [(True, True)] * both
    one = {str(i): p[0] for i, p in enumerate(pairs)}
    other = {str(i): p[1] for i, p in enumerate(pairs)}
    assert chance_of_luck(one, other) == pytest.approx(expected)


def test_the_table_of_the_saved_answers(capsys: pytest.CaptureFixture[str]) -> None:
    data = Path(__file__).parent.parent / "data"
    assert cli.main(["--data", str(data), "results"]) == 0
    table = capsys.readouterr().out
    assert "| classifier | 161 of 200" in table
    assert "| lookup | 141 of 200" in table
    assert "| always other | 59 of 200" in table


def test_a_run_that_isnt_finished_gets_no_score() -> None:
    with pytest.raises(ValueError, match="2 questions have no answer"):
        score([], [question(1, "other", False), question(2, "other", False)], TYPES)


def test_the_published_test_numbers(capsys: pytest.CaptureFixture[str]) -> None:
    data = Path(__file__).parent.parent / "data"
    assert cli.main(["--data", str(data), "results", "--questions", "test"]) == 0
    table = capsys.readouterr().out
    readme = (data.parent / "README.md").read_text(encoding="utf-8")
    for name, right in (("classifier", 335), ("qwen2.5-coder-7b", 254), ("lookup", 292)):
        assert f"| {name} | {right} of 400" in table
        assert f"{right}: " in readme
    assert "| 53 | 334 | 335 (p = 1)" in table


def test_the_published_numbers_without_near_copies() -> None:
    root = Path(__file__).parent.parent
    questions = dataset.load_questions(root / "data", "test.jsonl")
    training = Seen(q.text for q in dataset.load_questions(root / "data", "train.jsonl.gz"))
    fresh = [q.id for q in questions if q.text not in training]
    right = {}
    for name in ("classifier", "qwen2.5-coder-7b"):
        answers = runner.load(root / "answers" / "test" / f"{name}.jsonl")
        marked = marks(answers, questions, TYPES)
        right[name] = sum(marked[i] for i in fresh)
    assert (len(fresh), right) == (329, {"classifier": 271, "qwen2.5-coder-7b": 200})
