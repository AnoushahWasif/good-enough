"""The official list of weakness types (CWE), and the short list the models choose from."""

import io
import re
import zipfile
from collections import Counter
from dataclasses import asdict, dataclass
from functools import cached_property
from typing import Any

import httpx
from defusedxml import ElementTree

VERSION = "5.1"
URL = f"https://cwe.mitre.org/data/xml/cwec_v{VERSION}.xml.zip"
MAX_XML_BYTES = 100 * 1024 * 1024
ALL_TYPES_VIEW = "1000"
OTHER = "other"


@dataclass(frozen=True)
class Weakness:
    id: str
    name: str
    usage: str  # MITRE's advice on using it as a label: Allowed, Discouraged, ...
    parents: tuple[str, ...]
    terms: tuple[str, ...]  # other names, such as "XSS"

    @property
    def is_clear(self) -> bool:
        """MITRE discourages labels that say too little, such as "Improper Input Validation"."""
        return self.usage.startswith("Allowed")


def parse(xml: bytes) -> dict[str, Weakness]:
    root = ElementTree.fromstring(xml)
    ns = {"c": root.tag[1:].split("}")[0]}
    found = {}
    for node in root.iterfind("c:Weaknesses/c:Weakness", ns):
        name = node.get("Name")
        parents = tuple(
            f"CWE-{r.get('CWE_ID')}"
            for r in node.iterfind("c:Related_Weaknesses/c:Related_Weakness", ns)
            if r.get("Nature") == "ChildOf" and r.get("View_ID") == ALL_TYPES_VIEW
        )
        terms = [t.text for t in node.iterfind("c:Alternate_Terms/c:Alternate_Term/c:Term", ns)]
        # Names such as "... ('SQL Injection')" carry the common name in quotes.
        terms += re.findall(r"\('([^']+)'\)", name)
        usage = node.find("c:Mapping_Notes/c:Usage", ns)
        weakness = Weakness(
            id=f"CWE-{node.get('ID')}",
            name=name,
            usage=usage.text if usage is not None else "",
            parents=parents,
            terms=tuple(dict.fromkeys(terms)),
        )
        found[weakness.id] = weakness
    return found


def download(client: httpx.Client) -> dict[str, Weakness]:
    answer = client.get(URL)
    answer.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        entry = archive.infolist()[0]
        if entry.file_size > MAX_XML_BYTES:
            raise ValueError("the weakness list is larger than any real one")
        return parse(archive.read(entry))


def to_json(weaknesses: dict[str, Weakness]) -> list[dict[str, Any]]:
    return [asdict(w) for w in weaknesses.values()]


def from_json(rows: list[dict[str, Any]]) -> dict[str, Weakness]:
    return {
        r["id"]: Weakness(r["id"], r["name"], r["usage"], tuple(r["parents"]), tuple(r["terms"]))
        for r in rows
    }


def words(text: str) -> str:
    """Lower-case words with single spaces, so that "Use-After-Free" is "use after free"."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


@dataclass(frozen=True)
class Types:
    """The types a model can answer with. Everything else is "other"."""

    ids: tuple[str, ...]
    weaknesses: dict[str, Weakness]

    def of(self, cwe: str) -> str:
        """The listed type a label belongs to: itself, or the nearest one above it."""
        level, seen = [cwe], {cwe}
        while level:
            listed = [c for c in self.ids if c in level]
            if listed:
                return listed[0]
            above = [p for c in level if c in self.weaknesses for p in self.weaknesses[c].parents]
            level = [p for p in dict.fromkeys(above) if p not in seen]
            seen.update(level)
        return OTHER

    @cached_property
    def _names(self) -> dict[str, frozenset[str]]:
        names: dict[str, set[str]] = {i: set() for i in self.ids}
        for weakness in self.weaknesses.values():
            kind = self.of(weakness.id)
            if kind != OTHER:
                names[kind].update(map(words, (weakness.name, *weakness.terms)))
        return {k: frozenset(v) for k, v in names.items()}

    @cached_property
    def _meaning(self) -> dict[str, str]:
        meanings: dict[str, set[str]] = {}
        for weakness in self.weaknesses.values():
            # "Buffer overflow" is an official name of a type too vague to be anyone's answer.
            if not weakness.is_clear:
                continue
            # Some are written as pairs: "Insecure Direct Object Reference / IDOR".
            for name in (weakness.name, *(n for t in weakness.terms for n in t.split(" / "))):
                meanings.setdefault(words(name), set()).add(self.of(weakness.id))
        # A name can belong to several types. A listed one is what the question asked for.
        listed = {name: kinds - {OTHER} or {OTHER} for name, kinds in meanings.items()}
        return {name: next(iter(kinds)) for name, kinds in listed.items() if len(kinds) == 1}

    def called(self, name: str) -> str | None:
        """The answer an official name stands for: "CSRF", or "Memory Leak", which is "other"."""
        return self._meaning.get(words(name))

    def called_within(self, text: str) -> frozenset[str]:
        """The listed types with an official name inside a longer answer."""
        padded = f" {words(text)} "
        # One word is too little: "Overflow" is an official name of integer overflow, and "buffer
        # overflow" is something else.
        return frozenset(
            kind
            for name, kind in self._meaning.items()
            if kind != OTHER and " " in name and f" {name} " in padded
        )

    def named_in(self, text: str) -> frozenset[str]:
        """The types a text calls by name. Such a question can be answered by looking it up."""
        padded = f" {words(text)} "
        return frozenset(k for k, ns in self._names.items() if any(f" {n} " in padded for n in ns))


def choose(counts: Counter[str], weaknesses: dict[str, Weakness], size: int) -> Types:
    """The most common clear types. A type and one above it are counted as one."""
    chosen: list[str] = []
    # Equal counts are settled by id, so the same data always gives the same list.
    for cwe, _ in sorted(counts.items(), key=lambda c: (-c[1], c[0])):
        if len(chosen) == size:
            break
        if cwe not in weaknesses or not weaknesses[cwe].is_clear:
            continue
        if Types(tuple(chosen), weaknesses).of(cwe) != OTHER:
            continue
        above = Types((cwe,), weaknesses)
        chosen = [c for c in chosen if above.of(c) == OTHER] + [cwe]
    return Types(tuple(chosen), weaknesses)
