# Grant cases, 2.1.0 (2026-12-08)

Rerun with `evals/run_cases.py`; its header describes the isolation. Answers, grades and costs: `runs.jsonl`. Models: `claude-sonnet-5-5`, `claude-haiku-5-5`; grader `claude-opus-5-5`, same vendor. The grader was not told arm or model, but could often infer the arm from the prompt wording and the skill's `[CITATION NEEDED]`-style markers, so it was not blinded.

**Both cases passed in both arms, so they do not show that `grant.md` helps.**

`table fallback:` all cells are at the maximum, so a figure adds nothing to `summary.tsv`.

| Arm | Expectations passed | Skill loaded |
|---|---|---|
| skill | 28 / 28 | 7 / 8 |
| no skill | 28 / 28 | 0 / 8 |

Two runs per case, model and arm. The cases need to be harder before they can discriminate.
