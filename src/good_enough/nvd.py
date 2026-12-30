"""Download published CVEs from the NVD, the US government's vulnerability database."""

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx

URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
PAGE = 2000
PAUSE = 6.5  # without a key the NVD allows five requests in 30 seconds
TRIES = 5
MAX_PAGE_BYTES = 100 * 1024 * 1024


class NvdError(Exception):
    pass


@dataclass(frozen=True)
class Window:
    """Publication dates, both included."""

    first: date
    last: date

    def params(self) -> dict[str, str]:
        after = self.last + timedelta(days=1)
        return {
            "pubStartDate": f"{self.first}T00:00:00.000",
            "pubEndDate": f"{after}T00:00:00.000",
        }

    def __contains__(self, day: date) -> bool:
        return self.first <= day <= self.last

    def __str__(self) -> str:
        return f"{self.first}_{self.last}"


@dataclass(frozen=True)
class Cve:
    id: str
    published: date
    publisher: str
    text: str
    # Who gave which weakness types. One source can give several.
    labels: dict[str, frozenset[str]]


def parse(record: dict[str, Any]) -> Cve | None:
    """None for a CVE that was withdrawn or has no English description."""
    if record["vulnStatus"] == "Rejected":
        return None
    text = next((d["value"] for d in record["descriptions"] if d["lang"] == "en"), "").strip()
    if not text:
        return None
    labels: dict[str, frozenset[str]] = {}
    for weakness in record.get("weaknesses", []):
        # The NVD also writes NVD-CWE-noinfo and NVD-CWE-Other, which aren't types.
        found = {d["value"] for d in weakness["description"] if d["value"].startswith("CWE-")}
        if found:
            labels[weakness["source"]] = labels.get(weakness["source"], frozenset()) | found
    return Cve(
        id=record["id"],
        published=date.fromisoformat(record["published"][:10]),
        publisher=record["sourceIdentifier"],
        text=text,
        labels=labels,
    )


def _get(client: httpx.Client, params: dict[str, Any], sleep: Callable[[float], None]) -> bytes:
    problem = ""
    for attempt in range(TRIES):
        if attempt:
            sleep(15 * attempt)
        try:
            answer = client.get(URL, params=params)
        except httpx.TransportError as error:
            problem = type(error).__name__
            continue
        # 403 is how the NVD says "too many requests".
        if answer.status_code in {403, 429} or answer.status_code >= 500:
            problem = f"HTTP {answer.status_code}"
            continue
        if answer.status_code != 200:
            raise NvdError(f"the NVD answered HTTP {answer.status_code}")
        if len(answer.content) > MAX_PAGE_BYTES:
            raise NvdError("a page is larger than any real one")
        return answer.content
    raise NvdError(f"the NVD didn't answer after {TRIES} tries ({problem})")


def _check(content: bytes, start: int) -> dict[str, Any]:
    try:
        page = json.loads(content)
        good = page["startIndex"] == start and isinstance(page["totalResults"], int)
        good = good and isinstance(page["vulnerabilities"], list)
    except (ValueError, KeyError, TypeError):
        good = False
    if not good:
        raise NvdError(f"the page at {start} isn't what was asked for")
    return dict(page)


def fetch(
    window: Window,
    folder: Path,
    client: httpx.Client,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Save every page of a window. Pages already there are kept, so a stopped run continues."""
    target = folder / str(window)
    target.mkdir(parents=True, exist_ok=True)
    start, total = 0, 1
    while start < total:
        path = target / f"{start:06}.json"
        if path.exists():
            page = _check(path.read_bytes(), start)
        else:
            content = _get(
                client,
                {**window.params(), "resultsPerPage": PAGE, "startIndex": start},
                sleep,
            )
            page = _check(content, start)
            # Written whole or not at all: half a page must not look finished.
            partial = path.with_suffix(".part")
            partial.write_bytes(content)
            partial.replace(path)
            sleep(PAUSE)
        total = page["totalResults"]
        start += PAGE
    return total


def load(window: Window, folder: Path) -> Iterator[Cve]:
    """The CVEs of a downloaded window, oldest id first. Refuses an incomplete download."""
    records: dict[str, dict[str, Any]] = {}
    total = None
    for path in sorted((folder / str(window)).glob("*.json")):
        page = _check(path.read_bytes(), int(path.stem))
        total = page["totalResults"]
        for entry in page["vulnerabilities"]:
            records[entry["cve"]["id"]] = entry["cve"]
    if total is None or len(records) != total:
        raise NvdError(f"{window}: {len(records)} of {total or 'no'} CVEs. Run fetch again")
    for _, record in sorted(records.items()):
        cve = parse(record)
        if cve is not None and cve.published in window:
            yield cve
