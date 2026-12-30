import argparse
import json
import platform
import sys
from pathlib import Path

import httpx

from good_enough import agreement, dataset, nvd, runner, scoring, weakness
from good_enough.ollama import Ollama
from good_enough.simple import Classifier, Lookup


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


def _model(name: str, data: Path, types: weakness.Types, client: httpx.Client) -> runner.Model:
    if name == "lookup":
        return Lookup(types, dataset.load_questions(data, "train.jsonl.gz"))
    if name == "classifier":
        return Classifier(dataset.load_questions(data, "train.jsonl.gz"))
    return Ollama(name, client)


def _run(data: Path, name: str, answers: Path, machine: str) -> None:
    dataset.check(data)
    # Only the tuning set for now. The test set is opened once, when nothing can change any more.
    questions = dataset.load_questions(data, "tune.jsonl")
    types = dataset.load_types(data)
    with httpx.Client(timeout=300) as client:
        path = runner.run(
            questions,
            _model(name, data, types, client),
            answers / "tune",
            {"machine": machine},
            lambda done: print(f"\r{done} of {len(questions)}", end="", flush=True),
        )
    result = scoring.score(runner.load(path), questions, types)
    print(f"\nright:           {result.right}")
    print(f"text not naming: {result.right_when_not_named}")
    print(f"unreadable:      {result.unreadable}")
    print(f"seconds, median: {result.median_seconds:.2g}")


def _results(data: Path) -> None:
    dataset.check(data)
    questions = dataset.load_questions(data, "tune.jsonl")
    types = dataset.load_types(data)
    runs = {p.stem: runner.load(p) for p in sorted((data.parent / "answers/tune").glob("*.jsonl"))}
    if not runs:
        raise dataset.DataError("no answers yet")
    marks = {name: scoring.marks(answers, questions, types) for name, answers in runs.items()}
    order = sorted(runs, key=lambda name: -sum(marks[name].values()))
    best = order[0]
    print("| Model | Right | When the text doesn't name it | Unreadable | Luck, against the best |")
    print("|---|---|---|---|---|")
    for name in order:
        result = scoring.score(runs[name], questions, types)
        luck = "" if name == best else f"{scoring.chance_of_luck(marks[name], marks[best]):.2g}"
        hard = result.right_when_not_named
        print(f"| {name} | {result.right} | {hard} | {result.unreadable} | {luck} |")


COMMANDS = {
    "fetch": (_fetch, "download the CVEs from the NVD (a few minutes)"),
    "build": (_build, "make the question sets, once"),
    "check": (_check, "check that the question sets are unchanged"),
    "results": (_results, "a table of all saved answers"),
    "agreement": (_agreement, "how often two official sources agree"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="good-enough")
    parser.add_argument("--data", type=Path, default=Path("data"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, text) in COMMANDS.items():
        commands.add_parser(name, help=text)
    run = commands.add_parser("run", help="ask one model the tuning questions")
    run.add_argument("model", help="lookup, classifier, or a name from: ollama list")
    run.add_argument("--answers", type=Path, default=Path("answers"))
    here = platform.processor() or platform.machine()
    run.add_argument("--machine", default=here, help="saved with the times (default: %(default)s)")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            _run(args.data, args.model, args.answers, args.machine)
        else:
            COMMANDS[args.command][0](args.data)
    except KeyboardInterrupt:
        print("\nstopped. The same command continues", file=sys.stderr)
        return 130
    except (
        nvd.NvdError,
        dataset.DataError,
        runner.ModelError,
        httpx.HTTPError,
        OSError,
        ValueError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
