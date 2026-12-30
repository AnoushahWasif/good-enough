# good-enough

Which AI model is good enough for a real security job, and when is it worth paying for a bigger one?

The job: read the description of a published security hole (a CVE) and name the type of weakness. Several models do it on the same questions. The project compares how often they're right, what they cost and how long they take, then tests a setup where a small model answers first and passes on only what it's unsure about.

**Status:** in progress. The questions are frozen, and the local models are being asked the tuning questions. The plan is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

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

## Quick start

Needs [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run good-enough check      # the questions are the frozen ones
uv run good-enough agreement  # how often two official sources agree
uv run pytest

# with Ollama running: ask a model the 200 tuning questions, continues if stopped
uv run good-enough run qwen2.5-coder:3b
```

## License

MIT, see [LICENSE](LICENSE).
