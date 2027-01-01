"""Everything the page shows, in one file. The page works the scores out itself."""

import json
import statistics
from pathlib import Path
from typing import Any

from good_enough import dataset, prompt, routing, runner, scoring
from good_enough.questions import Question
from good_enough.runner import Answer
from good_enough.weakness import Types

RESULTS = Path("web/src/results.json")


def _answer(answer: Answer, types: Types) -> dict[str, Any]:
    said = scoring.read(answer.text, types)
    short: dict[str, Any] = {"said": said}
    if answer.certainty is not None:
        short["sure"] = round(answer.certainty, 6)
    if said is None:
        short["text"] = answer.text
    return short


def _questions(
    questions: list[Question], runs: dict[str, list[Answer]], types: Types, with_text: bool
) -> list[dict[str, Any]]:
    answers = {name: {a.id: a for a in given} for name, given in runs.items()}
    return [
        {"id": q.id, "answer": q.answer, "named": q.named}
        | ({"text": q.text} if with_text else {})
        | {"answers": {name: _answer(given[q.id], types) for name, given in answers.items()}}
        for q in questions
    ]


def results(root: Path) -> str:
    data = root / "data"
    dataset.check(data)
    routes, versions = routing.frozen(data)
    types = dataset.load_types(data)
    sets, models = {}, {}
    for which in ("tune", "test"):
        folder = root / "answers" / which
        runs = {name: runner.load(folder / f"{name}.jsonl") for name in versions}
        questions = dataset.load_questions(data, f"{which}.jsonl")
        sets[which] = _questions(questions, runs, types, with_text=which == "test")
        # The test comes last, so these are its times.
        models = {
            name: {
                "seconds": round(statistics.median(a.seconds for a in given), 4),
                "machine": runner.about(folder, name)["machine"],
            }
            for name, given in runs.items()
        }
    everything = {
        "names": prompt.NAMES,
        "routes": [{"first": r.first, "second": r.second, "cutoff": r.cutoff} for r in routes],
        "models": models,
        "sets": sets,
    }
    return json.dumps(everything, ensure_ascii=False, separators=(",", ":")) + "\n"
