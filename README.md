# good-enough

Which AI model is good enough for a real security job, and when is it worth paying for a bigger one?

The job: read the description of a published security hole (a CVE) and name the type of weakness. Several models do it on the same questions. The project compares how often they're right, what they cost and how long they take, then tests a setup where a small model answers first and passes on only what it's unsure about.

**Status:** in progress. The questions are frozen, and four models have answered the tuning questions. Nothing has been asked the test questions yet. The plan is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## The questions

| Set | Published | Questions | Text names the weakness (at least) |
|---|---|---|---|
| Test | 1 to 15 December 2026 | 400 | 151 (38%) |
| Tuning | 24 to 30 November 2026 | 200 | 88 (44%) |
| Training, for the simple classifier | 1 to 23 November 2026 | 9,404 | 4,417 (47%) |

- **New on purpose.** Only models that learned nothing after October 2026 are tested, so none can have seen the answers.
- **Answers:** the 20 most common weakness types, or "other". Always saying "other" is right 149 times in 400.
- **No near-copies** inside the tuning and test sets. Some publishers use one sentence for dozens of CVEs.
- **Two official sources agree 95.4% of the time** (94.4 to 96.2, on 1,931 older CVEs that both labelled). That is the yardstick for the models.

How the sets were made is in [data/README.md](data/README.md).

## First numbers, on the tuning questions

These are for choosing settings. They aren't the result: that comes from the 400 test questions, which are asked once, when nothing can change any more.

| Model | Right, of 200 | The 20 listed types, of 141 | "Other", of 59 |
|---|---|---|---|
| Simple classifier (counts words, learned from 9,404 CVEs) | 161: 80.5% (74.5 to 85.4) | 109 | 52 |
| qwen2.5-coder 7B | 145: 72.5% (65.9 to 78.2) | 122 | 23 |
| Lookup (finds an official name in the text, else "other") | 141: 70.5% (63.8 to 76.4) | 87 | 54 |
| qwen2.5-coder 3B | 119: 59.5% (52.6 to 66.1) | 111 | 8 |

- **The simple classifier leads, but only because of "other".** On the listed types the 7B gets more right. The AI models rarely admit that nothing on the list fits.
- **It isn't an even contest.** The classifier saw thousands of labelled examples, the AI models saw none.
- **The 7B and the lookup can't be told apart** with 200 questions, and the classifier's lead over the 7B is only just more than luck would give (p = 0.048).
- The rules for reading an answer were corrected after looking at these answers: the 7B had copied "other (none of the above)" from the question, and 26 of those were first marked as unreadable.

## Quick start

Needs [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run good-enough check      # the questions are the frozen ones
uv run good-enough agreement  # how often two official sources agree
uv run pytest
uv run good-enough results    # tables of the saved answers, routes included

# with Ollama running: ask a model the 200 tuning questions, continues if stopped
uv run good-enough run qwen2.5-coder:3b
```

## License

MIT, see [LICENSE](LICENSE).
