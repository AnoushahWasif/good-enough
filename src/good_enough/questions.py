"""Turn CVEs into questions with one clear answer, and split them into fixed sets."""

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass

from good_enough.nvd import Cve
from good_enough.weakness import OTHER, Types, Weakness, words

# Two texts that share this part of their words are the same text with another product name.
SAME = 0.6


@dataclass(frozen=True)
class Question:
    id: str
    published: str
    publisher: str
    text: str
    cwe: str
    answer: str
    named: bool  # the text gives the answer away by calling the weakness by its name


def label(cve: Cve, weaknesses: dict[str, Weakness]) -> str | None:
    """The one clear type every source agrees on, or None."""
    given = frozenset[str]().union(*cve.labels.values())
    if len(given) != 1:
        return None
    (cwe,) = given
    return cwe if cwe in weaknesses and weaknesses[cwe].is_clear else None


def ask(cve: Cve, types: Types) -> Question | None:
    cwe = label(cve, types.weaknesses)
    if cwe is None or re.search(r"\bCWE-\d", cve.text):
        return None
    answer = types.of(cwe)
    return Question(
        id=cve.id,
        published=cve.published.isoformat(),
        publisher=cve.publisher,
        text=cve.text,
        cwe=cwe,
        answer=answer,
        named=answer != OTHER and answer in types.named_in(cve.text),
    )


def _word_set(text: str) -> frozenset[str]:
    # Version numbers and ids differ between copies of the same text.
    return frozenset(w for w in words(text).split() if not any(c.isdigit() for c in w))


def _similar(one: frozenset[str], other: frozenset[str]) -> bool:
    if not one or not other:
        return one == other
    # The overlap can't reach SAME when the sizes are too far apart, and this is much faster.
    if min(len(one), len(other)) < SAME * max(len(one), len(other)):
        return False
    shared = len(one & other)
    return shared >= SAME * (len(one) + len(other) - shared)


class Seen:
    """Remembers texts and recognises near-copies of them."""

    def __init__(self, texts: Iterable[str] = ()):
        self._sets: dict[frozenset[str], None] = dict.fromkeys(map(_word_set, texts))

    def __contains__(self, text: str) -> bool:
        new = _word_set(text)
        return new in self._sets or any(_similar(new, old) for old in self._sets)

    def add(self, text: str) -> None:
        self._sets[_word_set(text)] = None


def pick(questions: Iterable[Question], size: int, seed: str, seen: Seen) -> list[Question]:
    """A random sample without near-copies. The same seed always gives the same one."""

    def order(question: Question) -> str:
        return hashlib.sha256(f"{seed}:{question.id}".encode()).hexdigest()

    picked: list[Question] = []
    for question in sorted(questions, key=order):
        if len(picked) == size:
            return picked
        if question.text not in seen:
            seen.add(question.text)
            picked.append(question)
    if len(picked) < size:
        raise ValueError(f"only {len(picked)} different questions, {size} needed")
    return picked
