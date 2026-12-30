import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from good_enough import cli, dataset, prompt, routing, runner, scoring
from good_enough.routing import NotFrozenError, Route, best_cutoff, combine, random_does_as_well
from good_enough.runner import Answer

DATA = Path(__file__).parent.parent / "data"
SURE = {"a": 0.9, "b": 0.6, "c": 0.3, "d": 0.1}


def answers(sure: dict[str, float | None], seconds: float = 1.0) -> list[Answer]:
    return [Answer(i, "", c, 0, 0, seconds) for i, c in sure.items()]


def test_only_the_unsure_are_passed_on() -> None:
    route = Route("small", "big", 0.6)
    assert route.passed_on(answers({**SURE, "e": None})) == {"c", "d", "e"}


def test_a_route_can_lose_a_right_answer_too() -> None:
    first = {"a": True, "b": False, "c": True, "d": False}
    second = {"a": False, "b": True, "c": False, "d": True}
    assert combine(first, second, {"c", "d"}) == {"a": True, "b": False, "c": False, "d": True}


def test_passing_on_costs_the_time_of_both() -> None:
    both = answers(dict(SURE)), answers(dict(SURE), 10.0)
    assert routing.seconds(*both, {"c"}) == pytest.approx(3.5)
    assert routing.seconds(*both, set()) == 1.0


def test_of_equal_cutoffs_the_one_that_passes_on_least() -> None:
    marks = {
        "small": {"a": True, "b": True, "c": False, "d": False},
        "big": {"a": True, "b": True, "c": True, "d": True},
    }
    runs = {"small": answers(dict(SURE)), "big": answers(dict(SURE))}
    route = best_cutoff(("small", "big"), runs, marks)
    assert route.passed_on(runs["small"]) == {"c", "d"}


def test_against_random() -> None:
    first = {str(i): i >= 5 for i in range(50)}
    second = dict.fromkeys(first, True)
    unsure = {str(i) for i in range(5)}
    assert random_does_as_well(first, second, unsure) < 0.001
    assert random_does_as_well(first, second, set(first)) == 1.0
    assert random_does_as_well(first, first, unsure) == 1.0


def test_the_frozen_settings_are_what_the_tuning_answers_give() -> None:
    routes, versions = routing.frozen(DATA)
    questions, types = dataset.load_questions(DATA, "tune.jsonl"), dataset.load_types(DATA)
    folder = DATA.parent / "answers/tune"
    runs = {n: runner.load(folder / f"{n}.jsonl") for n in versions}
    marks = {n: scoring.marks(a, questions, types) for n, a in runs.items()}
    assert routes == [best_cutoff(pair, runs, marks) for pair in routing.PAIRS]
    assert versions == {n: runner.about(folder, n)["version"] for n in versions}


def test_a_choice_is_never_replaced(tmp_path: Path) -> None:
    routes = [Route("small", "big", 0.5)]
    routing.freeze(tmp_path, routes, {"small": {"version": "1"}})
    assert routing.frozen(tmp_path) == (routes, {"small": "1"})
    with pytest.raises(FileExistsError):
        routing.freeze(tmp_path, [], {})


def test_not_frozen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(NotFrozenError, match="test set stays closed"):
        routing.frozen(tmp_path)
    routing.freeze(tmp_path, [], {})
    monkeypatch.setattr(prompt, "VERSION", "another")
    with pytest.raises(NotFrozenError, match="question was changed"):
        routing.frozen(tmp_path)


class Stub:
    name = "lookup"

    def __init__(self, version: str):
        self.version = version

    def ask(self, text: str) -> runner.Reply:
        return runner.Reply("other", None, 0, 0, 0.0)


@pytest.mark.parametrize(("version", "code", "asked"), [("1", 0, 400), ("2", 1, 0)])
def test_only_a_frozen_version_gets_the_test_questions(
    version: str, code: int, asked: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def model(name: str, data: Path, types: Any, client: httpx.Client) -> Stub:
        return Stub(version)

    monkeypatch.setattr(cli, "_model", model)
    command = ["--data", str(DATA), "run", "lookup", "--questions", "test"]
    assert cli.main([*command, "--answers", str(tmp_path)]) == code
    assert len(runner.load(tmp_path / "test" / "lookup.jsonl")) == asked


def test_the_settings_can_be_read_by_anyone() -> None:
    settings = json.loads((DATA / routing.SETTINGS).read_text(encoding="utf-8"))
    assert settings.keys() == {"prompt", "models", "routes"}
