"""A cheap model answers first and passes on what it's unsure about.

Worked out from saved answers. No model is asked anything here.
"""

import json
import random
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from good_enough import prompt
from good_enough.runner import Answer

SETTINGS = "settings.json"
# Which model answers first and which one gets the rest.
PAIRS = (("classifier", "qwen2.5-coder-7b"), ("qwen2.5-coder-3b", "qwen2.5-coder-7b"))
# Coarse on purpose: 200 questions can't tell 0.61 from 0.62.
CUTOFFS = tuple(n / 20 for n in range(1, 21))
SHUFFLES = 10_000


class NotFrozenError(Exception):
    pass


@dataclass(frozen=True)
class Route:
    first: str
    second: str
    cutoff: float

    @property
    def name(self) -> str:
        return f"{self.first}, unsure below {self.cutoff:g}: {self.second}"

    def passed_on(self, answers: Iterable[Answer]) -> set[str]:
        return {a.id for a in answers if a.certainty is None or a.certainty < self.cutoff}


def combine(first: dict[str, bool], second: dict[str, bool], passed: set[str]) -> dict[str, bool]:
    return {i: second[i] if i in passed else right for i, right in first.items()}


def seconds(first: Iterable[Answer], second: Iterable[Answer], passed: set[str]) -> float:
    """The mean per question. What is passed on costs the time of both models."""
    times = [a.seconds for a in first]
    return (sum(times) + sum(a.seconds for a in second if a.id in passed)) / len(times)


def best_cutoff(
    pair: tuple[str, str], answers: dict[str, list[Answer]], marks: dict[str, dict[str, bool]]
) -> Route:
    """The cut-off with the most right answers. Of equally good ones, the lowest passes on least."""
    first, second = pair
    routes = [Route(first, second, c) for c in CUTOFFS]
    return max(
        routes,
        key=lambda r: (
            sum(combine(marks[first], marks[second], r.passed_on(answers[first])).values()),
            -r.cutoff,
        ),
    )


def random_does_as_well(first: dict[str, bool], second: dict[str, bool], passed: set[str]) -> float:
    """How often passing on as many questions, picked at random, gets at least as many right."""
    gains = [second[i] - first[i] for i in first]
    gain = sum(second[i] - first[i] for i in passed)
    dice = random.Random(1)  # noqa: S311  (nothing secret, and the same number every time)
    as_well = sum(sum(dice.sample(gains, len(passed))) >= gain for _ in range(SHUFFLES))
    return (as_well + 1) / (SHUFFLES + 1)


def freeze(folder: Path, routes: Iterable[Route], models: dict[str, dict[str, Any]]) -> Path:
    """Save everything that was chosen. Never replaces an earlier choice."""
    path = folder / SETTINGS
    settings = {
        "prompt": prompt.VERSION,
        "models": {n: m["version"] for n, m in models.items()},
        "routes": [asdict(r) for r in routes],
    }
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(settings, indent=2) + "\n")
    return path


def frozen(folder: Path) -> tuple[list[Route], dict[str, str]]:
    """The saved routes and model versions, if the question is still the same one."""
    path = folder / SETTINGS
    if not path.exists():
        raise NotFrozenError("the settings aren't frozen yet, so the test set stays closed")
    settings = json.loads(path.read_text(encoding="utf-8"))
    if settings["prompt"] != prompt.VERSION:
        raise NotFrozenError("the question was changed after the settings were frozen")
    return [Route(**r) for r in settings["routes"]], settings["models"]
