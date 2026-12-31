"""Name the weakness in one description, over HTTP.

The classifier answers. The test showed that a second model doesn't make it better, so there is
none unless GOOD_ENOUGH_SECOND names one. Either way, an unsure answer says so.
"""

import os
import threading
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from good_enough import dataset, routing, runner, scoring
from good_enough.ollama import Ollama
from good_enough.prompt import NAMES
from good_enough.runner import Model, ModelError
from good_enough.simple import Classifier
from good_enough.weakness import OTHER, Types

MAX_CHARACTERS = 4000  # nearly twice the longest test question
MAX_BYTES = 32 * 1024  # 4,000 characters written as \uXXXX, and room to spare
REQUESTS_A_MINUTE = 60
SECOND_MODEL_SECONDS = 30


class Description(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_CHARACTERS)
    ]


class Verdict(BaseModel):
    weakness: str
    cwe: str | None  # none for "other"
    certainty: float  # the classifier's, also when the second model answered
    needs_a_person: bool
    answered_by: str
    why: str


class PerMinute:
    """Counts requests per address, and forgets them all every minute, so it can't keep growing."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic):
        self._limit, self._clock = limit, clock
        self._lock = threading.Lock()
        self._minute, self._seen = 0, Counter[str]()

    def allows(self, address: str) -> bool:
        with self._lock:
            minute = int(self._clock() // 60)
            if minute != self._minute:
                self._minute, self._seen = minute, Counter()
            self._seen[address] += 1
            return self._seen[address] <= self._limit


class Judge:
    def __init__(self, first: Model, second: Model | None, cutoff: float, types: Types):
        self._first, self._second, self._cutoff, self._types = first, second, cutoff, types
        self._second_is_busy = threading.Lock()

    def _ask_second(self, text: str) -> tuple[str | None, str]:
        """An answer, or None and the reason there is none."""
        if self._second is None:
            return None, "there is no second model"
        # One at a time. Waiting in line would let a few requests hold up all the others.
        if not self._second_is_busy.acquire(blocking=False):
            return None, f"{self._second.name} was busy"
        try:
            answer = scoring.read(self._second.ask(text).text, self._types)
        except ModelError:
            return None, f"{self._second.name} didn't answer"
        finally:
            self._second_is_busy.release()
        return answer, "" if answer else f"{self._second.name} gave no answer from the list"

    def __call__(self, text: str) -> Verdict:
        reply = self._first.ask(text)
        certainty = reply.certainty or 0.0
        answer = scoring.read(reply.text, self._types) or OTHER
        by, unsure = self._first.name, certainty < self._cutoff
        why = f"{by} is at least {self._cutoff:.0%} sure"
        if unsure:
            other_answer, problem = self._ask_second(text)
            why = f"{by} is less than {self._cutoff:.0%} sure"
            if other_answer and self._second:
                answer, by = other_answer, self._second.name
                why += f", so {by} answered"
            else:
                why += f", and {problem}"
        return Verdict(
            weakness=NAMES[answer],
            cwe=None if answer == OTHER else answer,
            certainty=round(certainty, 3),
            needs_a_person=unsure,
            answered_by=by,
            why=why,
        )


def _refuse(status: int, reason: str) -> JSONResponse:
    return JSONResponse({"detail": reason}, status)


def create_app(judge: Judge, limit: PerMinute) -> FastAPI:
    app = FastAPI(title="good-enough", description="Names the weakness in a CVE description.")

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # The default answer repeats what was sent, and that can be long or private.
        return _refuse(422, "; ".join(str(e["msg"]) for e in error.errors()))

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method != "POST":
            return await call_next(request)
        if not limit.allows(request.client.host if request.client else ""):
            return _refuse(429, "too many requests, try again in a minute")
        # The server never reads past the stated length, so checking it here is enough.
        length = request.headers.get("content-length", "")
        if not length.isdecimal():
            return _refuse(411, "the length of the request is missing")
        if int(length) > MAX_BYTES:
            return _refuse(413, "the request is too large")
        return await call_next(request)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # Not async: the models would block every other request.
    @app.post("/classify")
    def classify(description: Description) -> Verdict:
        return judge(description.text)

    return app


def from_files() -> FastAPI:
    """What uvicorn starts. It learns from the pinned training questions, which takes a moment."""
    data = Path(os.environ.get("GOOD_ENOUGH_DATA", "data"))
    dataset.check(data)
    routes, versions = routing.frozen(data)
    route = next(r for r in routes if r.first == Classifier.name)
    second = None
    if name := os.environ.get("GOOD_ENOUGH_SECOND"):
        second = Ollama(name, httpx.Client(timeout=SECOND_MODEL_SECONDS))
        if runner.file_name(name) != route.second or second.version != versions[route.second]:
            raise routing.NotFrozenError(f"{name} isn't the second model that was measured")
    first = Classifier(dataset.load_questions(data, "train.jsonl.gz"))
    judge = Judge(first, second, route.cutoff, dataset.load_types(data))
    return create_app(judge, PerMinute(REQUESTS_A_MINUTE))
