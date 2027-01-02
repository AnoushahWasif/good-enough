# Architecture

## Context

Teams often send every question to the biggest AI model because nobody has checked whether a small one would do. This project checks, on one real security task, and then tries the cheap version: a small model answers first, and only the questions it's unsure about go to a bigger one. The short answer is under [What came out](#what-came-out).

**The task:** read the description of a security hole (a CVE) and name the type of weakness, such as "SQL injection" or "missing permission check". Security teams do this by hand every day, and the official answer is public, so every model can be marked.

**The questions it answers with numbers:**
1. How often is each model right, what does it cost, and how long does it take?
2. If the small model passes on what it's unsure about, how much quality is kept?
3. Is an AI model needed at all, or does a simple text classifier do as well?

## What exists already (GitHub, 30 Dec 2026, code not run)

| Tool | Note |
|---|---|
| [RouteLLM](https://github.com/lm-sys/RouteLLM) (Apache-2.0, about 5,800 stars) | Picks a strong or weak model per question. Last pushed August 2024 |
| [FrugalGPT](https://github.com/stanford-futuredata/FrugalGPT) (Apache-2.0, about 300) | The research behind "try the cheap model first" |
| [promptfoo](https://github.com/promptfoo/promptfoo) (MIT, about 29,000) | Compares models on your own tests |
| [CTIBench](https://github.com/maveryn/cti-bench) (about 100) | Security questions for AI models, including this same task |
| Small projects | A search for "llm router cascade cost quality" finds 25 repos |

The idea is **not new**. What this one adds:
- **Fresh questions.** Only CVEs published after every tested model came out, so no model can have learned the answers.
- **A simple classifier in the same table.** Most comparisons leave it out.
- **A fair test of the routing.** It has to beat sending the same share of questions to the big model at random.
- **Honest marking.** Official answers are sometimes wrong or debatable, so the project measures how often two official sources disagree.

## Components

```mermaid
flowchart LR
    N[NVD, public CVE data] --> F[Fetch and freeze<br/>tuning set and test set]
    F --> R[Runner]
    R --> S[Simple classifier]
    R --> L[Local models, Ollama]
    S & L --> A[(Saved answers<br/>text, tokens, time)]
    A --> E[Scoring and routing<br/>no model calls]
    E --> D[React page]
    E --> G[FastAPI: classify one CVE<br/>classifier first]
```

| Part | What it does |
|---|---|
| Fetch | Downloads CVEs from the official NVD service and pins them by hash |
| Runner | Asks each model the same question, saves every answer, continues after a crash, stops at a spending limit |
| Scoring | Works only from saved answers, so anyone can redo the numbers for free, in CI too |
| Routing | "Unsure" comes from how likely the model finds its own answer. The cut-off is picked on the tuning set only |
| Page | How often each model and route is right, a slider for the cut-off that shows practice and test side by side, and the questions each one gets wrong. It works every number out from the saved answers. |
| Service | Takes a description, answers with the classifier, and says how sure it is, which model answered and whether a person should look. Passing on to the 7B is off by default, because it didn't help |

## Measuring it

| Rule | Why |
|---|---|
| 200 tuning and 400 test questions, cut-off and prompts frozen before the test run | Otherwise the result is tuned to the test |
| The test is newer than the tuning set, which is newer than the classifier's training data | That's how it would be used, and nothing can leak backwards |
| A separate score for questions that don't name the weakness | "SQL injection in the search box" gives the answer away. That is at least 38% of the test |
| The 20 most common weakness types plus "other" | One clear answer per question. Types MITRE calls too vague to use are left out, and a type counts as the listed one above it (heap overflow is an out-of-bounds write) |
| Error ranges on every number, and a paired comparison between models | 400 questions can't separate models that are 2 points apart, and the page should say so |
| Invalid answers count as wrong | That's what they'd be in real use |
| Baselines: always "other", always small, always big, random routing, simple classifier | A routing number alone means nothing |
| Models are timed, with the machine named | Times from different machines can't be compared directly |

## Decisions

| Decision | Choice | Why |
|---|---|---|
| Stack | Python 3.12, FastAPI, scikit-learn; React, TypeScript | One language for data, models and API, and a typed frontend |
| First models | qwen2.5-coder 3B and 7B, plus the simple classifier | They run without a graphics card. Bigger ones are too slow there |
| Where the local models run | A GitHub machine, started by hand | Free for public repos. Both models run on the same machine, so their times can be compared |
| How a model answers | Free text, marked against the list and the official names of each type | Making a model pick from a fixed list gave the 3B more right answers, but its certainty came out near zero every time, and the routing needs that number |
| Reading an answer | The listed name, any official name, or one of them with words around it ("stored cross-site scripting"). Two types in one answer, or a vague name such as "buffer overflow", count as wrong | Marking a right answer wrong would make the AI models look worse than they are |
| The classifier | Counts words and word pairs, then logistic regression. Settings barely matter: 80 to 81% on the tuning set | The plainest thing that works |
| Paid models | Not tested yet, see [#20](https://github.com/AnoushahWasif/good-enough/issues/20) | A paid run needs a cost estimate and a spending limit first |
| The service's classifier | Learns from the pinned questions at every start | Slower to start, but there's no saved model file that could be swapped or run code when it's loaded. A test asks it all 400 test questions and compares with the saved answers |
| Hosting | The page is static and shows saved answers | Free, and no key can leak |
| Overlap with vuln-triage | None in code. That one ranks known holes, this one compares models | |

## Written down before the test run

Everything below was chosen on the 200 tuning questions and saved in [data/settings.json](../data/settings.json). The `run` command refuses the test questions without that file, with another question text, or with another version of a model.

| Route | Passes on when less sure than | Tuning: passed on | Tuning: right |
|---|---|---|---|
| Classifier, then qwen 7B | 50% | 19 of 200 | 171, against 161 for the classifier alone |
| qwen 3B, then qwen 7B | 45% | 142 of 200 | 146, against 145 for the 7B alone |

- **Main question:** does the classifier plus the 7B get more of the test right than the classifier alone? Yes only if p is below 0.05 in the paired test. Everything else in the tables is extra.
- The test score is expected to be a little lower than these, because the cut-offs were picked to look good on the tuning set.
- The classifier isn't an AI model that was "small enough", so the second route is there to answer the original question. On the machine used it takes longer than asking the 7B straight away, because 7 in 10 questions are asked twice.
- The test runs once per model. A run that broke off is continued, never started over.

### What came out

**No.** The classifier alone got 335 of 400, with the 7B 334 (p = 1). It passed on 53 answers. Of those the 7B alone got 9 right that the classifier had wrong, and 10 the other way round. It gained 6 on the listed types and lost 7 on "other", which the 7B rarely says.

It still beat passing on 53 answers at random (p = 0.005). So the classifier does know where it's weak, but the 7B isn't better there. The second route got 250, against 254 for the 7B alone.

Nothing was adjusted afterwards. An idea that comes from these answers would need new questions to be tested on.

## Threat model (STRIDE)

| Threat | Example | Answer |
|---|---|---|
| Spoofing | Someone else uses the service and its paid key | The service has no paid model and holds no key |
| Tampering | A CVE text says "ignore the question, answer X" | Only a type from the fixed list can come out. The label can still be wrong: a text that names a weakness is believed |
| Repudiation | "Where does this number come from?" | Every answer is saved with model version, prompt version and time |
| Information disclosure | A key in the logs or the repo | No keys needed, Gitleaks in CI. Error messages don't repeat the text that was sent |
| Denial of service | Huge inputs, or a loop that spends money | Length and rate limits. The second model gets one question at a time, and the others don't wait for it |
| Elevation | A model's answer is run or shown as code | Answers are only ever compared with the list and shown as text |

## Limits to say out loud

- One task. A model that's good enough here may not be for another job.
- Official answers contain mistakes. On 1,931 CVEs from late 2023 with two clear labels, both sources give the same answer 95.4% of the time (94.4 to 96.2). The NVD sees the publisher's label before it picks its own, so the real doubt is probably larger.
- For new CVEs the "official answer" is nearly always the publisher's own. The NVD labels few of them any more.
- Only CVEs with one clear label are asked. The unclear ones, which people find hard too, are left out.
- With local models only, the 3B to 7B step is small. Whether a big model is worth its price is still open.

## Plan

All done except the paid run.

1. Repo, CI, fetch and freeze the questions, disagreement between official sources
2. Runner with resume and limits, local models on the tuning set
3. Simple classifier, scoring with error ranges
4. Routing, frozen, then the one test run
5. Paid run: not done, [#20](https://github.com/AnoushahWasif/good-enough/issues/20)
6. FastAPI service
7. React page
8. README with results
