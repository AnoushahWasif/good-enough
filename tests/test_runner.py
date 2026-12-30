import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from good_enough import cli, dataset, prompt, runner
from good_enough.ollama import Ollama
from good_enough.questions import Question
from good_enough.runner import ModelError, Reply

DATA = Path(__file__).parent.parent / "data"
QUESTIONS = [Question(f"CVE-{i}", "", "", f"text {i}", "", "", False) for i in range(4)]


class Fake:
    name = "maker/fake:1b"

    def __init__(self, breaks_at: int = -1, version: str = "v1"):
        self.version = version
        self.asked: list[str] = []
        self._breaks_at = breaks_at

    def ask(self, text: str) -> Reply:
        if len(self.asked) == self._breaks_at:
            raise ModelError("gone")
        self.asked.append(text)
        return Reply('"SQL injection"\u2028', 0.5, 10, 3, 1.5)


def test_every_answer_is_kept(tmp_path: Path) -> None:
    counted: list[int] = []
    path = runner.run(QUESTIONS, Fake(), tmp_path, {}, counted.append)
    answers = runner.load(path)
    assert path.name == "maker-fake-1b.jsonl"
    assert [a.id for a in answers] == [q.id for q in QUESTIONS]
    assert answers[0].seconds == 1.5
    assert counted == [1, 2, 3, 4]


def test_a_stopped_run_continues(tmp_path: Path) -> None:
    with pytest.raises(ModelError):
        runner.run(QUESTIONS, Fake(breaks_at=2), tmp_path, {})
    path = tmp_path / "maker-fake-1b.jsonl"
    # The computer went off halfway through a line.
    path.write_bytes(path.read_bytes()[:-20])
    model = Fake()
    runner.run(QUESTIONS, model, tmp_path, {})
    assert model.asked == ["text 1", "text 2", "text 3"]
    assert [a.id for a in runner.load(path)] == [q.id for q in QUESTIONS]


def test_answers_from_different_runs_are_never_mixed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner.run(QUESTIONS[:1], Fake(), tmp_path, {"machine": "a"})
    with pytest.raises(ModelError, match=r"another version$"):
        runner.run(QUESTIONS, Fake(version="v2"), tmp_path, {"machine": "a"})
    with pytest.raises(ModelError, match=r"another machine$"):
        runner.run(QUESTIONS, Fake(), tmp_path, {"machine": "b"})
    monkeypatch.setattr(prompt, "VERSION", "new")
    with pytest.raises(ModelError, match=r"another prompt$"):
        runner.run(QUESTIONS, Fake(), tmp_path, {"machine": "a"})


def test_the_saved_answers_belong_to_this_prompt() -> None:
    for path in (DATA.parent / "answers").rglob("*.run.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["prompt"] == prompt.VERSION
        assert (
            len(runner.load(path.with_name(path.name.replace(".run.json", ".jsonl"))))
            == {"tune": 200, "test": 400}[path.parent.name]
        )


def test_the_prompt_has_a_name_for_every_type() -> None:
    assert set(prompt.NAMES) == {*dataset.load_types(DATA).ids, "other"}
    assert len(set(prompt.CHOICES)) == 21


# --- Ollama ---

Handler = Callable[[httpx.Request], httpx.Response]
GOOD = {
    "message": {"content": '"open redirect"'},
    "logprobs": [{"logprob": -0.5}, {"logprob": -0.193147}],
    "prompt_eval_count": 300,
    "eval_count": 5,
    "total_duration": 5_000_000_000,
    "load_duration": 2_000_000_000,
}


def ollama(chat: Handler) -> Ollama:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "m:1b", "digest": "abc"}]})
        return chat(request)

    return Ollama("m:1b", httpx.Client(transport=httpx.MockTransport(handle)))


def test_asks_ollama() -> None:
    sent = []

    def chat(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=GOOD)

    model = ollama(chat)
    reply = model.ask("the text")
    assert model.version == "abc"
    assert reply.certainty == pytest.approx(0.5, abs=1e-6)
    assert (reply.text, reply.tokens_in, reply.tokens_out) == ('"open redirect"', 300, 5)
    assert reply.seconds == 3.0
    assert sent[0]["messages"][1] == {"role": "user", "content": "the text"}
    assert sent[0]["messages"][0]["content"] == prompt.INSTRUCTIONS


def test_without_scores_the_certainty_is_unknown() -> None:
    reply = ollama(lambda _: httpx.Response(200, json=GOOD | {"logprobs": None})).ask("x")
    assert reply.certainty is None


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx.Response(500, text="not enough memory"), "not enough memory"),
        (httpx.Response(200, text="<html>"), "no answer from Ollama"),
        (httpx.Response(200, json={}), "left out 'prompt_eval_count'"),
        (httpx.Response(200, json=GOOD | {"prompt_eval_count": 2040}), "too long"),
    ],
)
def test_ollama_problems_are_told_plainly(answer: httpx.Response, message: str) -> None:
    with pytest.raises(ModelError, match=message):
        ollama(lambda _: answer).ask("x")


def test_ollama_isnt_running() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no")

    with pytest.raises(ModelError, match="ConnectError"):
        Ollama("m:1b", httpx.Client(transport=httpx.MockTransport(refuse)))


def test_a_model_that_isnt_there() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"models": []}))
    )
    with pytest.raises(ModelError, match="ollama pull m:1b"):
        Ollama("m:1b", client)


# --- the command ---


def test_the_run_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["--data", str(DATA), "run", "maker/fake:1b", "--answers", str(tmp_path)]
    monkeypatch.setattr(cli, "Ollama", lambda *_: Fake(breaks_at=5))
    assert cli.main(command) == 1
    assert "error: gone" in capsys.readouterr().err
    monkeypatch.setattr(cli, "Ollama", lambda *_: Fake())
    assert cli.main(command) == 0
    # The stand-in always answers "SQL injection".
    assert "right:           7 of 200" in capsys.readouterr().out


def test_ctrl_c_says_how_to_go_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def stop(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "Ollama", stop)
    command = ["--data", str(DATA), "run", "m", "--answers", str(tmp_path)]
    assert cli.main(command) == 130
    assert "continues" in capsys.readouterr().err
