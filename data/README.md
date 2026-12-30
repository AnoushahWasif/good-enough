# The question sets

Made once on 30 December 2026 with `good-enough fetch` and `good-enough build`. `manifest.json` holds a hash of every file, and `good-enough check` compares them. The NVD keeps changing its records, so a new download gives slightly different sets.

| File | What it is |
|---|---|
| `test.jsonl`, `tune.jsonl` | The questions |
| `train.jsonl.gz` | Every usable CVE from the three weeks before, for the simple classifier |
| `types.json` | The 20 answers. "other" is the 21st |
| `two-sources.jsonl.gz` | CVEs from October to December 2023 that two official sources labelled |
| `weaknesses.json.gz` | The parts of the CWE list used here |

## Which CVEs are used

A CVE becomes a question when all of this is true:
- It wasn't withdrawn and has an English description.
- Everyone who labelled it gave the same single type.
- MITRE allows that type as a label. Types it calls too vague, such as "Improper Input Validation", are left out.
- The description doesn't contain a CWE number.

The 20 answers are the most common types in the training days only. The tuning and test sets are random samples with a fixed seed. A text that shares 60% of its words with one already picked is skipped, including copies between the two sets. 71 of the 400 test questions do have such a near-copy in the training days. That helps the classifier, as it would in real use.

## Fields

`answer` is the right answer and `cwe` the original label. `named` is true when the text calls the right type by one of its official names. Other wordings aren't caught ("bypass through **a** user-controlled key"), so more texts give the answer away than are marked. The list wasn't extended by hand, because that would have meant tuning it on the test questions.

## Sources

- CVE records from the [NVD API](https://nvd.nist.gov/developers). This product uses the NVD API but is not endorsed or certified by the NVD.
- [CWE](https://cwe.mitre.org/) 5.1, © The MITRE Corporation. CWE is a trademark of The MITRE Corporation. Used under the [CWE terms of use](https://cwe.mitre.org/about/termsofuse.html).
