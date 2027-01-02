# good-enough

Do you need an AI model for a real security job, or is something simpler good enough?

The job: read the description of a new security hole (a CVE) and name the type of weakness. Two small AI models, a classifier that counts words and a plain name lookup all answered the same 400 questions.

**The answer here: no, the small AI models weren't needed.** The classifier was right 83.8% of the time, the better AI model 63.5%. Letting the AI model answer what the classifier was unsure about didn't help either.

**See it:** [anoushahwasif.github.io/good-enough](https://anoushahwasif.github.io/good-enough/), with every question and every answer

![The page: a bar chart of how often each model is right](docs/page.png)

## Results on the 400 test questions

Every model was asked once, after the settings were [frozen](docs/ARCHITECTURE.md#written-down-before-the-test-run).

| Model | Right, of 400 | The 20 listed types, of 251 | "Other", of 149 |
|---|---|---|---|
| Simple classifier (counts words, learned from 9,404 CVEs) | **335: 83.8%** (79.8 to 87.0) | 199 | 136 |
| Classifier, unsure answers passed to the 7B | 334: 83.5% (79.5 to 86.8) | 205 | 129 |
| Lookup (finds an official name in the text, else "other") | 292: 73.0% (68.4 to 77.1) | 149 | 143 |
| qwen2.5-coder 7B | 254: 63.5% (58.7 to 68.1) | 204 | 50 |
| qwen 3B, unsure answers passed to the 7B | 250: 62.5% (57.7 to 67.1) | 201 | 49 |
| qwen2.5-coder 3B | 179: 44.8% (40.0 to 49.6) | 165 | 14 |
| Always "other" | 149: 37.2% (32.7 to 42.1) | 0 | 149 |

- **For this job, neither small AI model is needed.** A classifier that counts words is right more often, and answers in a few milliseconds instead of about three seconds (the classifier ran on a laptop, the 7B on a GitHub machine without a graphics card).
- **The routing didn't help.** On the tuning questions, passing on the classifier's unsure answers gained 10 in 200. On the test it lost 1 in 400. The main question written down before the run gets a no.
- **The AI models rarely say that nothing on the list fits.** On the listed types the 7B does about as well as the classifier. On "other" it's right 50 times in 149.
- **It isn't an even contest.** The classifier saw thousands of labelled examples, the AI models saw none.
- **Near-copies help the classifier, but don't decide it.** 71 test questions closely resemble a training text. On the other 329 it gets 271 right (82.4%) and the 7B 200 (60.8%).

<details>
<summary>The 200 tuning questions, used to choose the settings</summary>

| Model | Right, of 200 |
|---|---|
| Classifier, unsure answers passed to the 7B | 171: 85.5% (80.0 to 89.7) |
| Simple classifier | 161: 80.5% (74.5 to 85.4) |
| qwen 3B, unsure answers passed to the 7B | 146: 73.0% (66.5 to 78.7) |
| qwen2.5-coder 7B | 145: 72.5% (65.9 to 78.2) |
| Lookup | 141: 70.5% (63.8 to 76.4) |
| qwen2.5-coder 3B | 119: 59.5% (52.6 to 66.1) |

The rules for reading an answer were corrected after looking at these: the 7B had copied "other (none of the above)" from the question, and 26 of those were first marked as unreadable.
</details>

## The questions

| Set | Published | Questions | Text names the weakness (at least) |
|---|---|---|---|
| Test | 1 to 15 December 2026 | 400 | 151 (38%) |
| Tuning | 24 to 30 November 2026 | 200 | 88 (44%) |
| Training, for the simple classifier | 1 to 23 November 2026 | 9,404 | 4,417 (47%) |

- **New on purpose.** Only models that learned nothing after October 2026 are tested, so none can have seen the answers.
- **Answers:** the 20 most common weakness types, or "other". Always saying "other" is right 149 times in 400.
- **No near-copies** inside the tuning and test sets. Some publishers use one sentence for dozens of CVEs.
- **Two official sources agree 95.4% of the time** (94.4 to 96.2, on 1,931 older CVEs that both labelled).

How the sets were made is in [data/README.md](data/README.md).

## How it works

```mermaid
flowchart LR
    N[Public CVE data] --> F[Frozen questions]
    F --> M[Classifier, lookup,<br/>qwen 3B and 7B]
    M --> A[(Every answer saved)]
    A --> S[Scores and routing]
    S --> P[Web page]
    F --> V[Service: classify one CVE]
```

- The settings, the question text and the model versions were fixed before the test questions were asked, and the main question was written down. The `run` command refuses the test questions otherwise.
- Every score is worked out from the saved answers, so you can redo them without running a model.
- The AI models ran on a free GitHub machine, started by hand.

Decisions, threat model and the full method are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## The service

It names the weakness in one description, and says when a person should look.

```sh
uv run uvicorn --factory good_enough.service:from_files   # ready after it has learned, up to a minute
curl http://127.0.0.1:8000/classify -H "content-type: application/json" -d '{"text": "SQL injection in the login form"}'
```

```json
{"weakness": "SQL injection", "cwe": "CWE-89", "certainty": 0.999, "needs_a_person": false,
 "answered_by": "classifier", "why": "classifier is at least 50% sure"}
```

- **The classifier answers**, because it won the test. On the test questions it was right in 306 of the 347 it was sure of (88%), and in 29 of the 53 it wasn't (55%).
- **A second model is off**, because it didn't help. `GOOD_ENOUGH_SECOND=qwen2.5-coder:7b` turns it on for unsure answers. If it's busy, broken or answers something else, the classifier's answer stays.
- **It believes what it reads.** A text that says "SQL injection" is labelled that, true or not. Text that isn't a CVE at all usually gets a confident "other".
- **Limits:** 4,000 characters, 60 requests a minute per address. It has no sign-in, so don't put it on the open internet as it is. Behind a proxy, all visitors share one address.

There is a [Dockerfile](Dockerfile) too, for the classifier only.

## Quick start

Needs [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run good-enough check      # the questions are the frozen ones
uv run good-enough agreement  # how often two official sources agree
uv run pytest
uv run good-enough results --questions test  # the tables above, from the saved answers

# with Ollama running: ask a model the 200 tuning questions, continues if stopped
uv run good-enough run qwen2.5-coder:3b
```

The page is in `web/` and needs Node 22. `uv run good-enough page` writes the file it reads.

```sh
cd web
npm ci
npm run dev
npm test
npm run build && npm run e2e   # in the Chrome that's installed
```

## What's where

| Folder | |
|---|---|
| `src/good_enough/` | Questions, models, scoring, routing, service |
| `data/` | The frozen questions and settings |
| `answers/` | What every model said |
| `web/` | The page (React, TypeScript) |
| `tests/`, `ci/` | Tests, and the checks that run on GitHub |

## Limits

- **One job.** Another one can come out differently.
- **Only two small AI models**, without examples in the question. A bigger one may do better: [#20](https://github.com/AnoushahWasif/good-enough/issues/20).
- **Only CVEs with one clear label.** The ones people disagree on were left out.
- **The official answers contain mistakes.** For new CVEs the label is nearly always the publisher's own.
- The page was checked in Chrome only.

## License

MIT, see [LICENSE](LICENSE).
