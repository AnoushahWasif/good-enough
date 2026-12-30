"""How often two official sources give the same CVE the same type.

A yardstick for the models, not a hard limit: the NVD can see the other source's label before it
picks its own, so the two are probably closer than strangers would be.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from good_enough.nvd import Cve
from good_enough.weakness import Types


@dataclass(frozen=True)
class Pair:
    id: str
    sources: tuple[str, str]
    cwes: tuple[str, str]


@dataclass(frozen=True)
class Share:
    count: int
    of: int

    @property
    def interval(self) -> tuple[float, float]:
        """95% Wilson interval."""
        z, n, p = 1.959964, self.of, self.count / self.of
        middle = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return middle - half, middle + half

    def __str__(self) -> str:
        low, high = self.interval
        return f"{self.count} of {self.of}: {self.count / self.of:.1%} ({low:.1%} to {high:.1%})"


def pairs(cves: Iterable[Cve], types: Types) -> list[Pair]:
    """CVEs that exactly two sources labelled, each with one clear type."""
    found = []
    for cve in cves:
        if len(cve.labels) != 2 or any(len(given) != 1 for given in cve.labels.values()):
            continue
        first, second = sorted(cve.labels)
        cwes = (next(iter(cve.labels[first])), next(iter(cve.labels[second])))
        if all(c in types.weaknesses and types.weaknesses[c].is_clear for c in cwes):
            found.append(Pair(cve.id, (first, second), cwes))
    return found


def same_label(found: list[Pair]) -> Share:
    return Share(sum(p.cwes[0] == p.cwes[1] for p in found), len(found))


def same_answer(found: list[Pair], types: Types) -> Share:
    return Share(sum(types.of(p.cwes[0]) == types.of(p.cwes[1]) for p in found), len(found))
