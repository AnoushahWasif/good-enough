"""Ask a model every question once, and keep every answer.

Scores are worked out from the saved answers, so they can be redone without a model.
"""

import json
import os
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from good_enough import prompt
from good_enough.questions import Question


class ModelError(Exception):
    pass


@dataclass(frozen=True)
class Reply:
    text: str
    certainty: float | None  # how likely the model found its own answer, 0 to 1
    tokens_in: int
    tokens_out: int
    seconds: float


@dataclass(frozen=True)
class Answer:
    id: str
    text: str
    certainty: float | None
    tokens_in: int
    tokens_out: int
    seconds: float


class Model(Protocol):
    name: str
    version: str

    def ask(self, text: str) -> Reply: ...


def file_name(model: str) -> str:
    return model.replace(":", "-").replace("/", "-")


def about(folder: Path, name: str) -> dict[str, Any]:
    return dict(json.loads((folder / f"{name}.run.json").read_text(encoding="utf-8")))


def load(path: Path) -> list[Answer]:
    # Not splitlines(): a reply can hold other line separators.
    lines = path.read_text(encoding="utf-8").split("\n") if path.exists() else []
    return [Answer(**json.loads(line)) for line in lines if line]


def _same_run(path: Path, about: dict[str, Any]) -> None:
    """Answers from another version or prompt can't be compared, so they're never mixed."""
    if not path.exists():
        path.write_text(json.dumps(about, indent=2) + "\n", encoding="utf-8", newline="\n")
        return
    before = json.loads(path.read_text(encoding="utf-8"))
    changed = [k for k, v in about.items() if before.get(k) != v]
    if changed:
        raise ModelError(f"{path.name} was made with another {' and '.join(changed)}")


def _drop_half_a_line(path: Path) -> None:
    """A crash while writing leaves a last line without an end. That question is asked again."""
    if path.exists():
        data = path.read_bytes()
        whole = data[: data.rfind(b"\n") + 1]
        if whole != data:
            path.write_bytes(whole)


def run(
    questions: Iterable[Question],
    model: Model,
    folder: Path,
    about: dict[str, Any],
    progress: Callable[[int], None] = lambda _: None,
) -> Path:
    """Ask what hasn't been answered yet. Stops at the first question that gets no reply."""
    folder.mkdir(parents=True, exist_ok=True)
    name = file_name(model.name)
    path = folder / f"{name}.jsonl"
    fixed = {"model": model.name, "version": model.version, "prompt": prompt.VERSION}
    _same_run(folder / f"{name}.run.json", fixed | about)
    _drop_half_a_line(path)
    done = {a.id for a in load(path)}
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for question in questions:
            if question.id in done:
                continue
            reply = model.ask(question.text)
            answer = Answer(id=question.id, **asdict(reply))
            file.write(json.dumps(asdict(answer), ensure_ascii=False) + "\n")
            file.flush()
            os.fsync(file.fileno())
            done.add(question.id)
            progress(len(done))
    return path
