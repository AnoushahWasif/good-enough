from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx
import pytest
from helpers import page, record, save

from good_enough import nvd
from good_enough.nvd import NvdError, Window

DAYS = Window(date(2026, 12, 1), date(2026, 12, 15))
Handler = Callable[[httpx.Request], httpx.Response]


def fetch(folder: Path, handler: Handler) -> tuple[int, list[float]]:
    waits: list[float] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return nvd.fetch(DAYS, folder, client, waits.append), waits


def test_asks_for_whole_days_and_every_page(tmp_path: Path) -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params)
        start = int(request.url.params["startIndex"])
        return httpx.Response(200, content=page([], start, total=4001))

    total, waits = fetch(tmp_path, answer)
    assert total == 4001
    assert [p["startIndex"] for p in asked] == ["0", "2000", "4000"]
    assert asked[0]["pubStartDate"] == "2026-12-01T00:00:00.000"
    assert asked[0]["pubEndDate"] == "2026-12-16T00:00:00.000"
    assert waits == [nvd.PAUSE] * 3


def test_continues_where_it_stopped(tmp_path: Path) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["startIndex"])
        if start:
            return httpx.Response(404)
        return httpx.Response(200, content=page([], start, total=2001))

    with pytest.raises(NvdError, match="404"):
        fetch(tmp_path, broken)

    asked = []

    def working(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["startIndex"])
        return httpx.Response(200, content=page([], 2000, total=2001))

    fetch(tmp_path, working)
    assert asked == ["2000"]


@pytest.mark.parametrize("status", [403, 429, 503])
def test_waits_longer_each_time_the_nvd_is_busy(tmp_path: Path, status: int) -> None:
    answers = [
        httpx.Response(status),
        httpx.Response(status),
        httpx.Response(200, content=page([])),
    ]
    _, waits = fetch(tmp_path, lambda _: answers.pop(0))
    assert waits == [15, 30, nvd.PAUSE]


def test_gives_up_in_the_end(tmp_path: Path) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    with pytest.raises(NvdError, match=r"5 tries \(ConnectTimeout"):
        fetch(tmp_path, down)


@pytest.mark.parametrize(
    "content", [b"<html>", b"[]", b"{}", page([], start=7), b'{"startIndex":0}']
)
def test_a_wrong_page_is_refused_and_not_saved(tmp_path: Path, content: bytes) -> None:
    with pytest.raises(NvdError, match="isn't what was asked for"):
        fetch(tmp_path, lambda _: httpx.Response(200, content=content))
    assert not list(tmp_path.rglob("*.json"))


def test_a_huge_page_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(nvd, "MAX_PAGE_BYTES", 10)
    with pytest.raises(NvdError, match="larger"):
        fetch(tmp_path, lambda _: httpx.Response(200, content=page([])))


def test_loads_what_can_be_used(tmp_path: Path) -> None:
    good = record(2, "2026-12-15", "CWE-79", " A bug. ")
    save(
        tmp_path,
        DAYS,
        [
            good,
            record(1, "2026-12-01", "NVD-CWE-noinfo", "Another."),
            record(3, "2026-12-02", "CWE-79", "Withdrawn", vulnStatus="Rejected"),
            record(4, "2026-12-02", "CWE-79", "No English", descriptions=[]),
            record(5, "2026-12-16", "CWE-79", "A day too late"),
        ],
    )
    first, second = nvd.load(DAYS, tmp_path)
    assert (first.id, first.labels) == ("CVE-2026-1", {})
    assert (second.text, second.labels) == ("A bug.", {"a": frozenset({"CWE-79"})})


def test_labels_of_one_source_are_put_together() -> None:
    twice = record(1, "2026-12-01", "CWE-79", "x")
    twice["weaknesses"] += record(1, "2026-12-01", "CWE-89", "x")["weaknesses"]
    parsed = nvd.parse(twice)
    assert parsed is not None
    assert parsed.labels == {"a": frozenset({"CWE-79", "CWE-89"})}


def test_an_incomplete_download_is_refused(tmp_path: Path) -> None:
    with pytest.raises(NvdError, match="0 of no CVEs"):
        list(nvd.load(DAYS, tmp_path))
    save(tmp_path, DAYS, [record(1, "2026-12-01", None, "x")])
    (tmp_path / str(DAYS) / "000000.json").write_bytes(page([], total=5))
    with pytest.raises(NvdError, match="0 of 5"):
        list(nvd.load(DAYS, tmp_path))
