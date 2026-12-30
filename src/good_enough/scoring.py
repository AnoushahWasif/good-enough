"""Read and mark saved answers. No model is needed for this."""

import math
import statistics
from collections.abc import Iterable
from dataclasses import dataclass

from good_enough import prompt
from good_enough.agreement import Share
from good_enough.questions import Question
from good_enough.runner import Answer
from good_enough.weakness import OTHER, Types, words

LISTED = {words(name): cwe for cwe, name in prompt.NAMES.items()}
LISTED[words(prompt.NONE_OF_THESE)] = OTHER  # some models copy the whole line


def read(text: str, types: Types) -> str | None:
    """The type an answer means, or None.

    Models say "XSS" or "stored cross-site scripting" when the list says "cross-site scripting".
    That is right, so every official name counts, and so does an answer with words around one.
    An answer that names two types isn't an answer.
    """
    exact = LISTED.get(words(text)) or types.called(text)
    if exact:
        return exact
    if {"not", "no", OTHER} & set(words(text).split()):
        return None  # "not SQL injection", "SQL injection or other"
    padded = f" {words(text)} "
    listed = {cwe for name, cwe in LISTED.items() if cwe != OTHER and f" {name} " in padded}
    named = types.called_within(text) | listed
    return next(iter(named)) if len(named) == 1 else None


def marks(
    answers: Iterable[Answer], questions: Iterable[Question], types: Types
) -> dict[str, bool]:
    """Right or wrong for every question. Refuses a run that isn't finished."""
    asked = {q.id: q.answer for q in questions}
    given = {a.id: read(a.text, types) for a in answers}
    if given.keys() != asked.keys():
        raise ValueError(f"{len(asked.keys() - given.keys())} questions have no answer yet")
    return {i: given[i] == answer for i, answer in asked.items()}


def chance_of_luck(one: dict[str, bool], other: dict[str, bool]) -> float:
    """How often two equally good models would differ at least this much (McNemar, exact).

    Only questions that exactly one of them got right say anything about which is better.
    """
    differs = [i for i in one if one[i] != other[i]]
    wins = sum(one[i] for i in differs)
    n, most = len(differs), max(wins, len(differs) - wins)
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(most, n + 1)) / 2**n)


@dataclass(frozen=True)
class Score:
    right: Share
    right_when_not_named: Share
    unreadable: int
    median_seconds: float


def score(answers: list[Answer], questions: list[Question], types: Types) -> Score:
    right = marks(answers, questions, types)
    hard = [right[q.id] for q in questions if not q.named]
    return Score(
        right=Share(sum(right.values()), len(right)),
        right_when_not_named=Share(sum(hard), len(hard)),
        unreadable=sum(read(a.text, types) is None for a in answers),
        median_seconds=statistics.median(a.seconds for a in answers),
    )
