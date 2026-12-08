# Filler flags in the saved rewrites (2026-12-08)

Rerun with `bench/prose/count_filler.py`; its header lists inputs and outputs. Lint rules: commit `c6316f6`, committed before this count.

**The count found nothing to compare:** no style flag in any rewrite, 0/48 without the skill and 0/46 with it forced (`fig_filler_by_item.png`). `flagged.tsv` is empty, so there is no sentence to check by hand.

This does not show that the models write no filler. The task was to tighten an existing paragraph, not to draft. The linter's recall is unmeasured, and only flagged sentences were due for a human read. It is separate from the paper run in `../../ANALYSIS_PLAN.md`.
