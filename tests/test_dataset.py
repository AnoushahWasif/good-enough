"""Builds small sets from made-up CVEs, and checks the real ones in data/."""

import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from helpers import WEAKNESSES, record, save

from good_enough import agreement, cli, dataset
from good_enough.dataset import DataError
from good_enough.nvd import Window
from good_enough.questions import Question, Seen

DATA = Path(__file__).parent.parent / "data"
NOUNS = [
    "shop",
    "router",
    "printer",
    "kettle",
    "camera",
    "lamp",
    "phone",
    "bridge",
    "tunnel",
    "garden",
]


@pytest.fixture
def raw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(dataset, "TUNE_SIZE", 3)
    monkeypatch.setattr(dataset, "TEST_SIZE", 4)
    folder = tmp_path / "raw"

    def some(first: int, day: str) -> list[dict[str, object]]:
        kinds = ["CWE-79", "CWE-80", "CWE-122"]
        return [
            record(first + i, day, kinds[i % 3], f"\u2028{noun} {day} {noun}s break {noun}ly")
            for i, noun in enumerate(NOUNS)
        ]

    november = some(100, "2026-11-05") + some(200, "2026-11-25")
    # Common in the test days only, so it must not become a type.
    late = record(400, "2026-12-03", "CWE-89", "Unlike anything before")
    save(folder, dataset.DOWNLOADS[0], november)
    save(folder, dataset.DOWNLOADS[1], [*some(300, "2026-12-02"), late])
    both = record(1, "2023-11-01", "CWE-79", "x")
    both["weaknesses"].append({"source": "b", "description": [{"value": "CWE-80"}]})
    save(folder, dataset.TWO_SOURCES, [both])
    return folder


def test_builds_the_same_files_every_time(raw: Path, tmp_path: Path) -> None:
    manifest = dataset.build(raw, tmp_path / "one", WEAKNESSES)
    dataset.build(raw, tmp_path / "two", WEAKNESSES)
    for path in (tmp_path / "one").iterdir():
        assert path.read_bytes() == (tmp_path / "two" / path.name).read_bytes()
    assert dataset.load_types(tmp_path / "one").ids == ("CWE-79", "CWE-122")
    assert manifest["sets"]["test.jsonl"]["questions"] == 4
    tune = dataset.load_questions(tmp_path / "one", "tune.jsonl")
    assert len(tune) == 3
    assert {q.published for q in tune} == {"2026-11-25"}
    pairs = dataset.load_pairs(tmp_path / "one")
    assert pairs == [agreement.Pair("CVE-2026-1", ("a", "b"), ("CWE-79", "CWE-80"))]


def test_a_changed_question_is_noticed(raw: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    dataset.build(raw, out, WEAKNESSES)
    dataset.check(out)
    path = out / "test.jsonl"
    changed = path.read_bytes().replace(b'"answer": "CWE-122"', b'"answer": "CWE-79"', 1)
    assert changed != path.read_bytes()
    path.write_bytes(changed)
    with pytest.raises(DataError, match=r"test\.jsonl was changed"):
        dataset.check(out)
    path.unlink()
    with pytest.raises(DataError, match=r"test\.jsonl is missing"):
        dataset.check(out)


def test_the_command_line(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert cli.main(["--data", str(DATA), "check"]) == 0
    assert cli.main(["--data", str(DATA), "agreement"]) == 0
    assert "same answer:" in capsys.readouterr().out
    assert cli.main(["--data", str(DATA), "build"]) == 1
    assert "frozen" in capsys.readouterr().err
    assert cli.main(["--data", str(tmp_path), "check"]) == 1


# --- the real sets ---


def test_the_real_sets_are_the_frozen_ones() -> None:
    dataset.check(DATA)


def test_the_real_sets_dont_overlap() -> None:
    train, tune, test = (
        dataset.load_questions(DATA, n) for n in ("train.jsonl.gz", "tune.jsonl", "test.jsonl")
    )
    assert (len(tune), len(test)) == (200, 400)
    ids = Counter(q.id for q in (*train, *tune, *test))
    assert max(ids.values()) == 1
    windows: list[tuple[list[Question], Window]] = [
        (train, dataset.TRAIN),
        (tune, dataset.TUNE),
        (test, dataset.TEST),
    ]
    for questions, window in windows:
        assert all(date.fromisoformat(q.published) in window for q in questions)
    seen = Seen()
    for question in (*tune, *test):
        assert question.text not in seen
        seen.add(question.text)


def test_the_real_answers_follow_from_the_labels() -> None:
    types = dataset.load_types(DATA)
    assert len(types.ids) == 20
    for question in dataset.load_questions(DATA, "test.jsonl"):
        assert types.of(question.cwe) == question.answer
        assert types.weaknesses[question.cwe].is_clear
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    assert sum(manifest["sets"]["test.jsonl"]["answers"].values()) == 400
