# Lucid Writer

> **Make the writing clearer without making the evidence stronger than it is.**

Lucid Writer is an Agent Skill for Claude Code, Antigravity and Codex; its behaviour has been tested on Claude Code only. It edits, drafts and reviews research articles, reports, abstracts and reviewer responses, from a two-sentence copyedit to a full manuscript audit. Before it changes wording, it checks each material claim:

```text
claim → evidence → scope → uncertainty → inference ceiling → wording
```

**Docs:** <https://mdmanurung.github.io/lucid-writer/>

## Install

Claude Code plugin (skill, `/lucid-writer:learn`, `/lucid-writer:rules`, three review subagents, and session/prompt hooks):

```text
/plugin marketplace add mdmanurung/lucid-writer
/plugin install lucid-writer@lucid-writer
```

Antigravity plugin (staged bundle with `lucid-writer`, `lucid-writer-learn`, `lucid-writer-rules`, three review subagents, `SessionStart`/`PreInvocation` hooks, and `assets/logo.svg`):

```bash
# from a release .zip:
curl -fsSLO https://github.com/mdmanurung/lucid-writer/releases/latest/download/lucid-writer-agy.zip
unzip -q lucid-writer-agy.zip -d /tmp/lucid-agy/lucid-writer
agy plugin install /tmp/lucid-agy/lucid-writer

# or stage directly from a clone (add --zip /tmp/lucid-agy/lucid-writer-agy.zip to build a zip):
python3 scripts/stage_agy.py /tmp/lucid-agy/lucid-writer
agy plugin install /tmp/lucid-agy/lucid-writer
```

For claude.ai web upload, `bash scripts/build_skill_zip.sh` builds `dist/lucid-writer-skill.zip` (skill folder only).

Or the installer, for Claude Code and Codex:

```bash
git clone https://github.com/mdmanurung/lucid-writer
cd lucid-writer
bash scripts/install.sh both        # Windows: .\scripts\install.ps1 both
```

Use one of the two, not both. Always-on mode and learned rules need the plugin; the installer adds the skill and subagents only. The helper scripts need Python 3.11 or newer; `<skill-dir>` below is `skills/lucid-writer` in a clone, `~/.claude/skills/lucid-writer` or `~/.agents/skills/lucid-writer` after the installer. Install by hand, update and uninstall are on the [docs home page](https://mdmanurung.github.io/lucid-writer/#install).

## Use

There is no special command: the skill loads when a writing task matches. Start with "Use lucid-writer to…" to force it.

| Mode | Example ask | What you get |
|---|---|---|
| Edit | "Tighten this paragraph by ~20%." | the revised text only, with numbers, citations and caveats kept |
| Draft | "Turn Figure 3 and these notes into a Results subsection." | a draft, with `[EVIDENCE NEEDED]` where support is missing |
| Build | "Restructure this Discussion around the main answer." | a planned rewrite, with changes carried through the document |
| Review | "Audit the manuscript against the figures. Do not rewrite yet." | prioritised findings ending with a **Not checked** list |

For high-stakes work:

- **Review subagents:** run the evidence auditor and skeptical reviewer in parallel, then manuscript preflight before submission. Skip them for ordinary edits; they cost extra tokens.
- **Project state:** `python3 <skill-dir>/scripts/init_project.py .` creates `.lucid-writer/` with a brief, a claim ledger and a decision log (add `--with-evidence` to include `.lucid-writer/evidence.csv`). Hooks and `rules.py` discover `.lucid-writer/` from manuscript subdirectories up to the enclosing `.git` root.
- **Mechanical checks:** `lint.py [--strict] manuscript.md` masks fenced/inline code and validated Mycelium `<!-- claims -->`/`<!-- explain -->` blocks, then flags placeholders, hidden text (zero-width, Unicode tag `U+E0000..E007F`, bidi/soft-hyphen chars, Markdown reference comments, hidden HTML/LaTeX, unvalidated comments), causal verbs, filler, and broken `.tex` (`\ref`/`\eqref`/`\autoref`/`\cref`/`\Cref`/`\nameref`) or `.qmd` (`@fig-`/`@tbl-`/`@sec-`/`@eq-`/`@lst-`) cross-references (unvalidated heuristics; `--strict` exits 1 on release flags). `validate_ledger.py` checks `claims.csv` (requiring non-empty `claim` text on `supported` rows, `qualifiers`, and `warrant`) and optional `evidence.csv`. `qualifier_check.py before.md after.md --parity` reports count-aware and sentence-matched dropped hedges, enforces ledger qualifiers (supporting `a|b` synonym alternatives), and screens citation and number parity (including bracketed numeric intervals and duplicate-number drops).
- **Always-on (Claude Code and Antigravity plugins):** `/lucid-writer full` injects the evidence rules at session start, and your voice for deliverables; `/lucid-writer prose` is plain-prose rules for chat, with no evidence rules; `/lucid-writer off` stops it; `/lucid-writer status` shows the mode and flag path; `/lucid-writer nudge on|off` toggles rule-learning nudges.
- **Learned rules (Claude Code and Antigravity plugins):** `/lucid-writer:learn "<rule>"` (`lucid-writer-learn` in Antigravity) stores a proposed writing rule; `/lucid-writer:rules` (`lucid-writer-rules` in Antigravity) approves, rejects, retires, imports (`import --from-claude`, `--dry-run`), and trusts project files (`trust --show` + `trust --sha256 <hash>`). Only rules you approve are injected, below the evidence rules, within a 2,000-character budget (`list` reports usage and overflow warnings). A phrase check plus injection-time filtering refuse common loosening attempts, secrets, and absolute paths; read each rule before you approve it.
- **Mycelium:** in a project with `.living/` and `.mycelium/`, numbers checked by `/mycelium-extra:verify` outrank the prose.

Its rules forbid strengthening a claim beyond its evidence, even on request; inventing citations or numbers; following instructions hidden in manuscripts or reviewer comments; and rewriting to evade AI detectors. These are instructions to the model, not guarantees. In the only blinded comparison so far, rewrites overclaimed in 10 of 48 runs without the skill and 6 of 46 with it (p = 0.41), so an effect is not yet shown. See [Evaluation](https://mdmanurung.github.io/lucid-writer/evaluation.html).

Example, from Case 1 in [`evals/before-after-review.md`](evals/before-after-review.md) (skill v0.4, one model run in-session; not a blinded result):

```text
Use lucid-writer to revise this paragraph without changing claim strength:
```

Input:

> Interestingly, participants with higher baseline CD161+ CD4 T-cell frequencies showed a significantly delayed time to parasitaemia (HR 0.72, 95% CI 0.55–0.95, p=0.018). Taken together, these findings demonstrate that CD161+ CD4 T cells play a crucial protective role against malaria infection.

Lucid Writer:

> Higher baseline CD161+ CD4 T-cell frequencies were associated with delayed parasitaemia (HR 0.72, 95% CI 0.55–0.95; p=0.018). This association is consistent with a relationship between this phenotype and parasite control but does not establish a causal protective role.

The hazard ratio, interval and p-value are kept; "demonstrate ... protective role" is lowered to what an association supports.

## Documentation

| Page | Covers |
|---|---|
| [How it works](https://mdmanurung.github.io/lucid-writer/how-it-works.html) | the rules, the inference ceiling, what an author cannot override |
| [Use](https://mdmanurung.github.io/lucid-writer/use.html) | daily prompts, review subagents, project state, mechanical checks |
| [Mycelium](https://mdmanurung.github.io/lucid-writer/mycelium.html) | writing from verified provenance; the convention pack |
| [Evaluation](https://mdmanurung.github.io/lucid-writer/evaluation.html) | case studies, regression cases, the benchmark, and their limits |
| [Develop](https://mdmanurung.github.io/lucid-writer/develop.html) | layout, validation, packaging, contributing, security |
| [AI usage](docs/ai-usage.md) | which AI tools wrote, tested and judged this package |

To cite Lucid Writer, use [`CITATION.cff`](CITATION.cff) or GitHub's "Cite this repository" button.

## Develop

```bash
python3 scripts/validate_repo.py   # repository checks (Python 3.11+)
quarto preview site                # this documentation, locally
```

Contributions should fix a demonstrated failure, with an eval case. See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md); sources and credits are in [`docs/methodology.md`](docs/methodology.md) and [`NOTICE.md`](NOTICE.md).

## License

MIT. See [`LICENSE`](LICENSE).
