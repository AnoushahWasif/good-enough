import argparse
import json
import platform
import sys
from pathlib import Path

import httpx

from good_enough import agreement, dataset, nvd, page, routing, runner, scoring, weakness
from good_enough.agreement import Share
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


def _run(data: Path, name: str, which: str, answers: Path, machine: str) -> None:
    dataset.check(data)
    # The test set is asked once, when nothing can change any more.
    versions = routing.frozen(data)[1] if which == "test" else {}
    questions = dataset.load_questions(data, f"{which}.jsonl")
    types = dataset.load_types(data)
    with httpx.Client(timeout=300) as client:
        model = _model(name, data, types, client)
        if which == "test" and versions.get(runner.file_name(name)) != model.version:
            raise routing.NotFrozenError(f"this version of {name} isn't in the frozen settings")
        path = runner.run(
            questions,
            model,
            answers / which,
            {"machine": machine},
            lambda done: print(f"\r{done} of {len(questions)}", end="", flush=True),
        )
    result = scoring.score(runner.load(path), questions, types)
    print(f"\nright:           {result.right}")
    print(f"text not naming: {result.right_when_not_named}")
    print(f"unreadable:      {result.unreadable}")
    print(f"seconds, median: {result.median_seconds:.2g}")


def _load_runs(data: Path, which: str) -> dict[str, list[runner.Answer]]:
    paths = sorted((data.parent / "answers" / which).glob("*.jsonl"))
    if not paths:
        raise dataset.DataError(f"no answers to the {which} questions yet")
    return {p.stem: runner.load(p) for p in paths}


def _freeze(data: Path) -> None:
    dataset.check(data)
    questions, types = dataset.load_questions(data, "tune.jsonl"), dataset.load_types(data)
    runs = _load_runs(data, "tune")
    marks = {name: scoring.marks(answers, questions, types) for name, answers in runs.items()}
    routes = [routing.best_cutoff(pair, runs, marks) for pair in routing.PAIRS]
    about = {n: runner.about(data.parent / "answers/tune", n) for n in runs}
    print(routing.freeze(data, routes, about).read_text(encoding="utf-8"))


def _results(data: Path, which: str) -> None:
    dataset.check(data)
    routes, _ = routing.frozen(data)
    questions, types = dataset.load_questions(data, f"{which}.jsonl"), dataset.load_types(data)
    runs = _load_runs(data, which)
    marks = {name: scoring.marks(answers, questions, types) for name, answers in runs.items()}
    marks["always other"] = {q.id: q.answer == weakness.OTHER for q in questions}
    passed = {r: r.passed_on(runs[r.first]) for r in routes}
    for route, ids in passed.items():
        marks[route.name] = routing.combine(marks[route.first], marks[route.second], ids)

    print(f"{len(questions)} {which} questions\n")
    print("| Model | Right | Listed types | Other | When the text doesn't name it |")
    print("|---|---|---|---|---|")
    for name in sorted(marks, key=lambda n: -sum(marks[n].values())):
        right = marks[name]
        listed = [right[q.id] for q in questions if q.answer != weakness.OTHER]
        other = [right[q.id] for q in questions if q.answer == weakness.OTHER]
        unnamed = [right[q.id] for q in questions if not q.named]
        shares = (Share(sum(m), len(m)) for m in (list(right.values()), listed, other, unnamed))
        print(f"| {name} | {' | '.join(map(str, shares))} |")

    print("\n| Route | Passed on | Right | First alone | Second alone | Random as good | Seconds |")
    print("|---|---|---|---|---|---|---|")
    for route, ids in passed.items():
        one, two, both = marks[route.first], marks[route.second], marks[route.name]
        alone = [
            f"{sum(m.values())} (p = {scoring.chance_of_luck(both, m):.2g})" for m in (one, two)
        ]
        luck = f"{routing.random_does_as_well(one, two, ids):.2g}"
        mean = f"{routing.seconds(runs[route.first], runs[route.second], ids):.2g}"
        print(f"| {route.name} | {len(ids)} | {sum(both.values())} | {' | '.join(alone)}", end="")
        print(f" | {luck} | {mean} |")


def _page(data: Path) -> None:
    path = data.parent / page.RESULTS
    path.write_text(page.results(data.parent), encoding="utf-8", newline="\n")
    print(f"wrote {path}")


COMMANDS = {
    "page": (_page, "write the file the web page reads"),
    "fetch": (_fetch, "download the CVEs from the NVD (a few minutes)"),
    "build": (_build, "make the question sets, once"),
    "check": (_check, "check that the question sets are unchanged"),
    "freeze": (_freeze, "choose the cut-offs on the tuning set and save them, once"),
    "agreement": (_agreement, "how often two official sources agree"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="good-enough")
    parser.add_argument("--data", type=Path, default=Path("data"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, text) in COMMANDS.items():
        commands.add_parser(name, help=text)
    run = commands.add_parser("run", help="ask one model the questions")
    results = commands.add_parser("results", help="tables of all saved answers")
    for command in (run, results):
        command.add_argument("--questions", choices=("tune", "test"), default="tune")
    run.add_argument("model", help="lookup, classifier, or a name from: ollama list")
    run.add_argument("--answers", type=Path, default=Path("answers"))
    here = platform.processor() or platform.machine()
    run.add_argument("--machine", default=here, help="saved with the times (default: %(default)s)")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            _run(args.data, args.model, args.questions, args.answers, args.machine)
        elif args.command == "results":
            _results(args.data, args.questions)
        else:
            COMMANDS[args.command][0](args.data)
    except KeyboardInterrupt:
        print("\nstopped. The same command continues", file=sys.stderr)
        return 130
    except (
        nvd.NvdError,
        dataset.DataError,
        runner.ModelError,
        routing.NotFrozenError,
        httpx.HTTPError,
        OSError,
        ValueError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
