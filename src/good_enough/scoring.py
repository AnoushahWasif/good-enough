"""Read and mark saved answers. No model is needed for this."""

import statistics
from collections.abc import Iterable
from dataclasses import dataclass

from good_enough import prompt
from good_enough.agreement import Share
from good_enough.questions import Question
from good_enough.runner import Answer
from good_enough.weakness import Types, words

LISTED = {words(name): cwe for cwe, name in prompt.NAMES.items()}


def read(text: str, types: Types) -> str | None:
    """The type an answer means, or None.

    Small models say "XSS" when the list says "cross-site scripting". That is right, so every
    official name of a type counts. A sentence around it doesn't: the question asks for a name.
    """
    return LISTED.get(words(text)) or types.called(text)


@dataclass(frozen=True)
class Score:
    right: Share
    right_when_not_named: Share
    unreadable: int
    median_seconds: float


def score(answers: Iterable[Answer], questions: Iterable[Question], types: Types) -> Score:
    asked = {q.id: q for q in questions}
    given = {a.id: a for a in answers}
    if given.keys() != asked.keys():
        raise ValueError(f"{len(asked.keys() - given.keys())} questions have no answer yet")
    read_as = {i: read(a.text, types) for i, a in given.items()}
    hard = [q for q in asked.values() if not q.named]
    return Score(
        right=Share(sum(read_as[i] == q.answer for i, q in asked.items()), len(asked)),
        right_when_not_named=Share(sum(read_as[q.id] == q.answer for q in hard), len(hard)),
        unreadable=sum(r is None for r in read_as.values()),
        median_seconds=statistics.median(a.seconds for a in given.values()),
    )
