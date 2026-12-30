import json
from datetime import date
from pathlib import Path
from typing import Any

from good_enough.nvd import Cve, Window
from good_enough.weakness import Weakness

WEAKNESSES = {
    w.id: w
    for w in (
        Weakness("CWE-74", "Injection", "Discouraged", (), ()),
        Weakness("CWE-79", "Cross-site Scripting", "Allowed", ("CWE-74",), ("XSS",)),
        Weakness("CWE-80", "Basic XSS", "Allowed", ("CWE-79",), ()),
        Weakness("CWE-89", "SQL Command", "Allowed", ("CWE-74",), ("SQL Injection",)),
        Weakness("CWE-787", "Out-of-bounds Write", "Allowed-with-Review", (), ()),
        Weakness("CWE-122", "Heap-based Buffer Overflow", "Allowed", ("CWE-787",), ()),
        Weakness("CWE-20", "Improper Input Validation", "Discouraged", (), ()),
        Weakness("CWE-900", "Goes in circles", "Allowed", ("CWE-901",), ()),
        Weakness("CWE-901", "Goes in circles too", "Allowed", ("CWE-900",), ()),
    )
}


def cve(number: int, text: str = "A bug.", day: str = "2026-12-01", **labels: str) -> Cve:
    return Cve(
        id=f"CVE-2026-{number}",
        published=date.fromisoformat(day),
        publisher="someone",
        text=text,
        labels={s: frozenset(given.split()) for s, given in labels.items()},
    )


def record(number: int, day: str, cwe: str | None, text: str, **more: Any) -> dict[str, Any]:
    weakness = {"source": "a", "description": [{"lang": "en", "value": cwe}]}
    return {
        "id": f"CVE-2026-{number}",
        "sourceIdentifier": "a",
        "published": f"{day}T10:00:00.000",
        "vulnStatus": "Received",
        "descriptions": [{"lang": "es", "value": "hola"}, {"lang": "en", "value": text}],
        "weaknesses": [weakness] if cwe else [],
    } | more


def page(records: list[dict[str, Any]], start: int = 0, total: int | None = None) -> bytes:
    return json.dumps(
        {
            "startIndex": start,
            "totalResults": len(records) if total is None else total,
            "vulnerabilities": [{"cve": r} for r in records],
        }
    ).encode()


def save(folder: Path, window: Window, records: list[dict[str, Any]]) -> None:
    target = folder / str(window)
    target.mkdir(parents=True)
    (target / "000000.json").write_bytes(page(records))
