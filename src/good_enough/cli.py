import argparse
import json
import sys
from pathlib import Path

import httpx

from good_enough import agreement, dataset, nvd, weakness


def _fetch(data: Path) -> None:
    with httpx.Client(timeout=90, headers={"User-Agent": "good-enough"}) as client:
        for window in (*dataset.DOWNLOADS, dataset.TWO_SOURCES):
            total = nvd.fetch(window, data / "raw", client)
            print(f"{window}: {total} CVEs")


def _build(data: Path) -> None:
    if (data / dataset.MANIFEST).exists():
        raise dataset.DataError("the questions are frozen. Delete the manifest to start over")
    with httpx.Client(timeout=90, follow_redirects=True) as client:
        weaknesses = weakness.download(client)
    print(json.dumps(dataset.build(data / "raw", data, weaknesses)["sets"], indent=2))


def _check(data: Path) -> None:
    dataset.check(data)
    print("the questions are the frozen ones")


def _agreement(data: Path) -> None:
    dataset.check(data)
    types, pairs = dataset.load_types(data), dataset.load_pairs(data)
    print("same label: ", agreement.same_label(pairs))
    print("same answer:", agreement.same_answer(pairs, types))


COMMANDS = {
    "fetch": (_fetch, "download the CVEs from the NVD (a few minutes)"),
    "build": (_build, "make the question sets, once"),
    "check": (_check, "check that the question sets are unchanged"),
    "agreement": (_agreement, "how often two official sources agree"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="good-enough")
    parser.add_argument("--data", type=Path, default=Path("data"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, text) in COMMANDS.items():
        commands.add_parser(name, help=text)
    args = parser.parse_args(argv)
    try:
        COMMANDS[args.command][0](args.data)
    except (nvd.NvdError, dataset.DataError, httpx.HTTPError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
