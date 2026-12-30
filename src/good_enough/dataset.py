"""Write the question sets once, and check that nobody changed them since."""

import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from good_enough import agreement, nvd, weakness
from good_enough.nvd import Window
from good_enough.questions import Question, Seen, ask, label, pick
from good_enough.weakness import OTHER, Types, Weakness

# A model may only be tested if it learned nothing after 31 October 2026. Every question was
# published later, so none can have seen the answers.
TRAIN = Window(date(2026, 11, 1), date(2026, 11, 23))
TUNE = Window(date(2026, 11, 24), date(2026, 11, 30))
TEST = Window(date(2026, 12, 1), date(2026, 12, 15))
DOWNLOADS = (Window(TRAIN.first, TUNE.last), TEST)
# The NVD hardly labels new CVEs any more, so two opinions on one CVE are found further back.
TWO_SOURCES = Window(date(2023, 10, 1), date(2023, 12, 31))

TYPE_COUNT = 20
TUNE_SIZE = 200
TEST_SIZE = 400
SEED = "good-enough-1"


class DataError(Exception):
    pass


def _write(path: Path, content: str) -> None:
    data = content.encode()
    # Without a time stamp the same rows always give the same file.
    path.write_bytes(gzip.compress(data, mtime=0) if path.suffix == ".gz" else data)


def _read(path: Path) -> str:
    data = path.read_bytes()
    return (gzip.decompress(data) if path.suffix == ".gz" else data).decode()


def _lines(rows: Iterable[dict[str, Any]]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def _rows(path: Path) -> list[dict[str, Any]]:
    # Not splitlines(): a description can hold other line separators, such as U+2028.
    return [json.loads(line) for line in _read(path).split("\n") if line]


def _pretty(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _digest(path: Path) -> str:
    return hashlib.sha256(_read(path).encode()).hexdigest()


def summary(questions: list[Question], types: Types) -> dict[str, Any]:
    answers = Counter(q.answer for q in questions)
    return {
        "questions": len(questions),
        "answer_named_in_text": sum(q.named for q in questions),
        "publishers": len({q.publisher for q in questions}),
        "answers": {t: answers[t] for t in (*types.ids, OTHER)},
    }


def build(raw: Path, out: Path, weaknesses: dict[str, Weakness]) -> dict[str, Any]:
    cves = [c for window in DOWNLOADS for c in nvd.load(window, raw)]
    # The list of types comes from the training days only. The test set has no say in it.
    labels = Counter(label(c, weaknesses) for c in cves if c.published in TRAIN)
    types = weakness.choose(
        Counter({k: v for k, v in labels.items() if k is not None}), weaknesses, TYPE_COUNT
    )
    asked = [q for c in cves if (q := ask(c, types))]
    by_window = {
        w: [q for q in asked if date.fromisoformat(q.published) in w] for w in (TRAIN, TUNE, TEST)
    }
    seen = Seen()
    sets = {
        "train.jsonl.gz": by_window[TRAIN],
        "tune.jsonl": pick(by_window[TUNE], TUNE_SIZE, SEED, seen),
        "test.jsonl": pick(by_window[TEST], TEST_SIZE, SEED, seen),
    }
    pairs = agreement.pairs(nvd.load(TWO_SOURCES, raw), types)

    out.mkdir(parents=True, exist_ok=True)
    _write(out / "weaknesses.json.gz", _pretty(weakness.to_json(weaknesses)))
    _write(out / "types.json", _pretty([{"id": i, "name": weaknesses[i].name} for i in types.ids]))
    _write(out / "two-sources.jsonl.gz", _lines(map(asdict, pairs)))
    for name, questions in sets.items():
        _write(out / name, _lines(map(asdict, questions)))
    earlier = Seen(q.text for q in sets["train.jsonl.gz"])
    manifest = {
        "weakness_list": weakness.VERSION,
        "seed": SEED,
        "windows": {"train": str(TRAIN), "tune": str(TUNE), "test": str(TEST)}
        | {"two_sources": str(TWO_SOURCES)},
        "published": {str(w): sum(c.published in w for c in cves) for w in by_window},
        "usable": {str(w): len(qs) for w, qs in by_window.items()},
        "sets": {name: summary(qs, types) for name, qs in sets.items()},
        "test_like_training": sum(q.text in earlier for q in sets["test.jsonl"]),
        "sha256": {p.name: _digest(p) for p in sorted(out.glob("*.json*")) if p.name != MANIFEST},
    }
    _write(out / MANIFEST, _pretty(manifest))
    return manifest


MANIFEST = "manifest.json"


def check(folder: Path) -> None:
    """Raise if a file differs from the one the results are measured on."""
    pinned = json.loads(_read(folder / MANIFEST))["sha256"]
    for name, digest in pinned.items():
        if not (folder / name).exists():
            raise DataError(f"{name} is missing")
        if _digest(folder / name) != digest:
            raise DataError(f"{name} was changed after it was frozen")


def load_types(folder: Path) -> Types:
    weaknesses = weakness.from_json(json.loads(_read(folder / "weaknesses.json.gz")))
    ids = tuple(t["id"] for t in json.loads(_read(folder / "types.json")))
    return Types(ids, weaknesses)


def load_questions(folder: Path, name: str) -> list[Question]:
    return [Question(**row) for row in _rows(folder / name)]


def load_pairs(folder: Path) -> list[agreement.Pair]:
    return [
        agreement.Pair(r["id"], tuple(r["sources"]), tuple(r["cwes"]))
        for r in _rows(folder / "two-sources.jsonl.gz")
    ]
