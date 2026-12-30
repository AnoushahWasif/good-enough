"""Ask a model that runs on this computer through Ollama."""

import math
from typing import Any

import httpx

from good_enough import prompt
from good_enough.runner import ModelError, Reply

URL = "http://127.0.0.1:11434"
# Enough for the longest name in the list.
MAX_ANSWER_TOKENS = 24
# Holds the instructions and the longest question. A smaller window needs less memory.
WINDOW = 2048


class Ollama:
    def __init__(self, name: str, client: httpx.Client):
        self.name = name
        self._client = client
        known = {m["name"]: m["digest"] for m in self._call("GET", "/api/tags")["models"]}
        if name not in known:
            raise ModelError(f"Ollama doesn't have {name}. Get it with: ollama pull {name}")
        self.version = known[name]

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            answer = self._client.request(method, URL + path, json=body)
            answer.raise_for_status()
            return dict(answer.json())
        except httpx.HTTPStatusError as error:
            raise ModelError(f"Ollama: {error.response.text.strip()[:200]}") from None
        except (httpx.TransportError, ValueError) as error:
            raise ModelError(f"no answer from Ollama ({type(error).__name__})") from None

    def ask(self, text: str) -> Reply:
        answer = self._call(
            "POST",
            "/api/chat",
            {
                "model": self.name,
                "stream": False,
                "logprobs": True,
                "keep_alive": "2m",
                # Ollama could be made to pick from the list, but then its scores come out near
                # zero for every answer, and they are what says how sure the model is.
                "options": {
                    "temperature": 0,
                    "seed": 1,
                    "num_ctx": WINDOW,
                    "num_predict": MAX_ANSWER_TOKENS,
                },
                "messages": [
                    {"role": "system", "content": prompt.INSTRUCTIONS},
                    {"role": "user", "content": text},
                ],
            },
        )
        try:
            if answer["prompt_eval_count"] + MAX_ANSWER_TOKENS > WINDOW:
                raise ModelError(
                    "the question is too long for the window, so its start was cut off"
                )
            chances = [token["logprob"] for token in answer.get("logprobs") or []]
            return Reply(
                text=answer["message"]["content"],
                certainty=math.exp(sum(chances)) if chances else None,
                tokens_in=answer["prompt_eval_count"],
                tokens_out=answer["eval_count"],
                # Loading the model is paid once, not per question.
                seconds=(answer["total_duration"] - answer["load_duration"]) / 1e9,
            )
        except KeyError as error:
            raise ModelError(f"Ollama left out {error}") from None
