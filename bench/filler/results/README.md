# Drafting filler measurement (2026-12-09)

Run with `../run_drafts.py`; its header lists stages, inputs and outputs. Notes come from the abstracts of three published papers (`../notes.yaml`). Separate from the paper run in `../../prose/ANALYSIS_PLAN.md`.

| Folder | What it holds |
|---|---|
| `probe/` | 24 drafts, no setup, judged with the first judge prompt |
| `full/` | 216 drafts (none, always-on, skill; 2 models; 12 notes; 3 repeats), first judge prompt |
| `full-rejudged/` | the same 216 drafts judged again with the revised prompt |

**Result:** filler per 100 words was 0.30 without lucid-writer, 0.21 always-on (30% lower) and 0.22 with the skill (27% lower) under the first judge (`full/fig_filler_per_note.png`). The revised judge gave 0.35, 0.25 (29%) and 0.24 (31%) (`full-rejudged/fig_filler_per_note.png`). Both are below the 50% the author set for keeping the rules unchanged.

**The judge is not reliable enough to settle this.** Between the two prompts, 64 of the first 90 marks survived, 26 dropped and 39 appeared. The author reviewed 12 marks: 5 were filler, 6 were not and 1 was unsure. After the prompt change, 5 of the 6 sentence types the author rejected were still marked. The revised prompt was written after seeing these results, so it is a deviation from the plan.

`claude-sonnet-5-5` fell about 50% with either setup under the first judge; `claude-haiku-5-5` barely changed. That split was not planned.

The prose rules in `hooks/rules/prose.md` and `references/patterns.md` were changed after this run, so no result here tests the new wording. The same vendor writes and judges. Twelve notes from three papers are not independent.
