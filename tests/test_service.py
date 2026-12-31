import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from good_enough import dataset, prompt, routing, runner, service
from good_enough.runner import ModelError, Reply
from good_enough.service import Judge, PerMinute, create_app

DATA = Path(__file__).parent.parent / "data"
TYPES = dataset.load_types(DATA)


class Says:
    version = "1"

    def __init__(self, name: str, text: str, certainty: float | None = None):
        self.name, self.text, self.certainty = name, text, certainty
        self.asked: list[str] = []

    def ask(self, text: str) -> Reply:
        self.asked.append(text)
        return Reply(self.text, self.certainty, 0, 0, 0.0)


class Broken(Says):
    def ask(self, text: str) -> Reply:
        raise ModelError("no answer from Ollama")


def client(first: Says, second: Says | None = None, limit: int = 1000) -> TestClient:
    return TestClient(create_app(Judge(first, second, 0.5, TYPES), PerMinute(limit)))


SURE = Says("first", "SQL injection", 0.5)
UNSURE = Says("first", "SQL injection", 0.49)


def test_a_sure_answer_is_not_passed_on() -> None:
    second = Says("second", "XSS")
    answer = client(SURE, second).post("/classify", json={"text": "a hole"})
    assert answer.json() == {
        "weakness": "SQL injection",
        "cwe": "CWE-89",
        "certainty": 0.5,
        "needs_a_person": False,
        "answered_by": "first",
        "why": "first is at least 50% sure",
    }
    assert second.asked == []


def test_an_unsure_answer_is_passed_on_and_still_needs_a_person() -> None:
    body = client(UNSURE, Says("second", "other")).post("/classify", json={"text": "x"}).json()
    assert (body["weakness"], body["cwe"], body["answered_by"]) == ("other", None, "second")
    assert body["needs_a_person"] is True


@pytest.mark.parametrize(
    ("second", "reason"),
    [
        (None, "there is no second model"),
        (Broken("second", ""), "second didn't answer"),
        (Says("second", "<script>alert(1)</script>"), "second gave no answer from the list"),
    ],
)
def test_without_a_second_answer_the_first_one_stays(second: Says | None, reason: str) -> None:
    body = client(UNSURE, second).post("/classify", json={"text": "x"}).json()
    assert (body["weakness"], body["answered_by"]) == ("SQL injection", "first")
    assert body["needs_a_person"] is True
    assert body["why"] == f"first is less than 50% sure, and {reason}"


def test_a_busy_second_model_is_not_waited_for() -> None:
    started, finish = threading.Event(), threading.Event()

    class Slow(Says):
        def ask(self, text: str) -> Reply:
            started.set()
            assert finish.wait(10)
            return Reply("XSS", None, 0, 0, 0.0)

    judge = Judge(UNSURE, Slow("second", ""), 0.5, TYPES)
    answers = []
    thread = threading.Thread(target=lambda: answers.append(judge("one")))
    thread.start()
    assert started.wait(10)
    assert judge("two").why.endswith("second was busy")
    finish.set()
    thread.join()
    assert answers[0].answered_by == "second"
    assert judge("three").answered_by == "second"


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"[]",
        b"{",
        b'{"text": 5}',
        b'{"text": "  \\n "}',
        b'{"text": null}',
        b'{"text": "\\ud800"}',
        b'{"text": "' + b"secret" * 700 + b'"}',
        b"\xff\xfe",
        b"[" * 20_000,
    ],
)
def test_bad_input_is_refused_and_not_repeated(body: bytes) -> None:
    answer = client(SURE).post(
        "/classify", content=body, headers={"content-type": "application/json"}
    )
    assert answer.status_code in (400, 422)  # 400 when it's nested too deeply to read
    assert len(answer.text) < 300
    assert "secret" not in answer.text


def test_the_longest_text_fits_however_it_is_written() -> None:
    text = "\\u06c1" * service.MAX_CHARACTERS
    json_type = {"content-type": "application/json"}
    answer = client(SURE).post("/classify", content=f'{{"text": "{text}"}}', headers=json_type)
    assert answer.status_code == 200


def test_large_and_endless_requests() -> None:
    def endless() -> Iterator[bytes]:
        yield b"{"

    web = client(SURE)
    assert web.post("/classify", content=b" " * (service.MAX_BYTES + 1)).status_code == 413
    assert web.post("/classify", content=endless()).status_code == 411


def test_too_many_requests() -> None:
    web = client(SURE, limit=2)
    codes = [web.post("/classify", json={"text": "x"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert web.get("/health").status_code == 200


def test_the_count_starts_again_each_minute() -> None:
    now = [0.0]
    limit = PerMinute(1, lambda: now[0])
    assert [limit.allows("a"), limit.allows("a"), limit.allows("b")] == [True, False, True]
    now[0] = 60.0
    assert limit.allows("a")


@pytest.fixture(scope="module")
def real() -> TestClient:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GOOD_ENOUGH_DATA", str(DATA))
        patch.delenv("GOOD_ENOUGH_SECOND", raising=False)
        patch.setattr(service, "REQUESTS_A_MINUTE", 10_000)
        return TestClient(service.from_files())


def test_the_service_answers_what_was_measured(real: TestClient) -> None:
    saved = {
        a.id: a.text for a in runner.load(DATA.parent / "answers" / "test" / "classifier.jsonl")
    }
    for question in dataset.load_questions(DATA, "test.jsonl"):
        body = real.post("/classify", json={"text": question.text}).json()
        assert body["weakness"] == saved[question.id]


@pytest.mark.parametrize("name", ["qwen2.5-coder:3b", "qwen2.5-coder:7b"])
def test_a_second_model_that_was_not_measured(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def ollama(name: str, _: object) -> Says:
        return Says(name, "")

    monkeypatch.setenv("GOOD_ENOUGH_DATA", str(DATA))
    monkeypatch.setenv("GOOD_ENOUGH_SECOND", name)
    monkeypatch.setattr(service, "Ollama", ollama)
    with pytest.raises(routing.NotFrozenError, match="isn't the second model"):
        service.from_files()


def test_every_answer_has_a_name() -> None:
    assert set(prompt.NAMES) == {*TYPES.ids, "other"}
