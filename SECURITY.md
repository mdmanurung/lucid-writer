# Security

Agent Skills may contain executable scripts and hooks. Audit the repository before installing or running code from an untrusted fork.

## What each component reads and writes

| Component | Reads | Writes |
|---|---|---|
| `skills/lucid-writer/scripts/lint.py`, `qualifier_check.py`, `validate_ledger.py` | the files you name | nothing |
| `init_project.py` | nothing | `.lucid-writer/` in the directory you name |
| `voice_profile.py` | the papers you name | stdout, or the `--out` file (never an existing one without `--force`) |
| `rules.py` (via `/lucid-writer:learn`, `/lucid-writer:rules`) | the global and project `rules.json` (plus a source store on `import`) | `~/.claude/lucid-writer/rules.json` (or `$PLUGIN_DATA/rules.json` / `<appDataDir>/plugin_data/lucid-writer/rules.json` in Antigravity); a project's `.lucid-writer/rules.json` only with `--scope project` |
| Always-on hooks (`hooks/*.js`, Claude Code and Antigravity plugins) | the mode flag, global `rules.json` and `voice.md`, and a project's `.lucid-writer/rules.json` and `voice.md` only when their sha256 is trusted | `.lucid-writer-mode` and `.lucid-writer-nudge` in `~/.claude/` (under `$CLAUDE_CONFIG_DIR` when set) or Antigravity's plugin data dir |
| `scripts/install.sh`, `install.ps1` | this repository | `~/.claude/skills/`, `~/.agents/skills/`, `~/.claude/agents/`, `~/.codex/agents/` |
| `scripts/stage_agy.py`, `scripts/build_skill_zip.sh` | this repository | only the staged directory or `.zip` archive path you name |

All of them use only the Python standard library or Node built-ins. None makes a network request, reads credentials or sends manuscript content anywhere. `lint.py` is a local heuristic screen (checking placeholders, hidden text including zero-width, Unicode tag `U+E0000..E007F`, and bidi/soft-hyphen characters, Markdown reference comments, hidden HTML/LaTeX styles, and unvalidated HTML or paired Mycelium comments) and does not classify authorship. The bench scripts under `bench/` are development tools, not part of the installed skill; `bench/external/sample_pairs.py` downloads public corpora when you run it.

The hooks inject text into the model's context. A project's `rules.json` and `voice.md` load only after you review them with `/lucid-writer:rules trust` (`trust --show` followed by `trust --sha256 <hash>`); any edit needs trust again. Symlinked *project* `.lucid-writer/rules.json` and `.lucid-writer/voice.md` files are never loaded or trusted (a *global* `voice.md` may be a symlink to a regular file `<= 64 KB`), and `hooks/lib.js` re-validates active rules at injection time against the loosening denylist, secrets, and absolute paths.

## Reporting a vulnerability

Report it privately at <https://github.com/mdmanurung/lucid-writer/security/advisories/new>. Do not open a public issue for a vulnerability.
