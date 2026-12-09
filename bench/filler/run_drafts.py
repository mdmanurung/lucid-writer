#!/usr/bin/env python3
"""Purpose: how much filler do models write when drafting from notes, with and without lucid-writer?

Descriptive, and separate from the paper run in ../prose/ANALYSIS_PLAN.md.
Setups: none; always-on (hooks/rules/prose.md + full.md as appended system prompt, no voice);
skill (skills/lucid-writer/ as a plugin, requested in the prompt). Sessions load no user settings.
Run:     uv run --quiet --no-project --with pyyaml --with matplotlib bench/filler/run_drafts.py STAGE
         STAGE: controls (check the judge) | probe (no setup, 1 draft per note and model) |
                full (all setups, 3 repeats) | rejudge (judge the saved full drafts again with the
                current judge prompt, no new drafting). Stages spend model quota.
Inputs:  notes.yaml, judge_prompt.md, controls.yaml, ../../hooks/rules/, ../../skills/lucid-writer/
Outputs: results/<stage>/drafts.jsonl    one row per draft: text, marked sentences, words, rate
         results/<stage>/marked.tsv      every marked sentence, for the human read
         results/<stage>/fig_filler_per_note.png
"""

import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5"]  # author's choice
JUDGE = "claude-opus-5-5"
STAGES = {"probe": (["none"], 1), "full": (["none", "always-on", "skill"], 3)}  # setups, repeats
FLOOR = 0.25  # filler sentences per 100 words; below it after the probe, stop (author)
KEEP = 0.5  # reduction against no setup needed to keep the rules unchanged (author)
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def claude(prompt, model, workdir, extra=()):
    command = ["claude", "-p", prompt, "--model", model, "--setting-sources", "project",
               "--strict-mcp-config", "--no-session-persistence", "--tools", "Skill,Read",
               "--allowedTools", "Skill,Read", "--output-format", "stream-json", "--verbose", *extra]
    done = subprocess.run(command, cwd=workdir, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=600, check=True)
    events = [json.loads(line) for line in done.stdout.splitlines()]
    result = next(e for e in events if e["type"] == "result")
    loaded = any(b["type"] == "tool_use" and b["name"] == "Skill" for e in events
                 if e["type"] == "assistant" for b in e["message"]["content"])
    return result["result"], result["total_cost_usd"], loaded


def sentences(text):
    # Markers would tell the judge which setup wrote the draft, so drop them first.
    text = re.sub(r"\s*\[(?:CITATION NEEDED|EVIDENCE NEEDED|AUTHOR CHECK)[^\]]*\]", "", text)
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(text.split())) if s]


def judge(text, workdir):
    parts = sentences(text)
    numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(parts, 1))
    prompt = (HERE / "judge_prompt.md").read_text() + f"\n<paragraph>\n{numbered}\n</paragraph>"
    reply, cost, _ = claude(prompt, JUDGE, workdir)
    marks = json.loads(reply[reply.index("["):reply.rindex("]") + 1])
    marked = [{"n": m["n"], "code": m["code"], "sentence": parts[m["n"] - 1]} for m in marks]
    return marked, len(" ".join(parts).split()), cost


def check_judge(workdir):
    failed = []
    for case in yaml.safe_load((HERE / "controls.yaml").read_text()):
        marked, _, _ = judge(case["text"], workdir)
        got = sorted({m["n"] for m in marked})
        print(f"{case['id']}: expected {case['filler']}, marked {got}")
        if got != case["filler"]:
            failed.append(case["id"])
    if failed:
        sys.exit(f"judge check failed: {failed}")


def figure(rows, setups, path):
    notes = sorted({r["note"] for r in rows})
    plt.rcParams.update({"font.size": 7})
    fig, ax = plt.subplots(figsize=(183 / 25.4, 100 / 25.4))
    for setup, marker, color in zip(setups, "os^", ("#777777", "#0072B2", "#D55E00")):
        rates = [[r["rate"] for r in rows if r["note"] == n and r["setup"] == setup] for n in notes]
        offset = (setups.index(setup) - (len(setups) - 1) / 2) * 0.22
        ax.plot([sum(v) / len(v) for v in rates], [y + offset for y in range(len(notes))], marker,
                color=color, ms=4, label=setup)
    ax.axvline(FLOOR, color="0.5", lw=0.6, ls="--")
    ax.set_yticks(range(len(notes)), notes)
    ax.set_xlabel(f"filler sentences per 100 words, mean per note (dashed: stop floor {FLOOR})")
    ax.set_xlim(left=-0.05)
    ax.grid(axis="x", color="0.85", lw=0.3)
    ax.legend(loc="center left", bbox_to_anchor=(1, 0.5), frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=300)


def main():
    stage = sys.argv[1]
    notes = yaml.safe_load((HERE / "notes.yaml").read_text())["notes"]
    with tempfile.TemporaryDirectory() as tmp:
        workdir, plugin = Path(tmp, "work"), Path(tmp, "plugin")
        workdir.mkdir()
        if stage == "controls":
            check_judge(workdir)
            return
        out = HERE / "results" / ("full-rejudged" if stage == "rejudge" else stage)
        out.mkdir(parents=True)  # never overwrite a run
        check_judge(workdir)
        if stage == "rejudge":
            saved = [json.loads(line) for line in (HERE / "results" / "full" / "drafts.jsonl").read_text().splitlines()]

            def again(row):
                marked, words, cost = judge(row["text"], workdir)
                return row | {"marked": marked, "words": words, "rate": 100 * len(marked) / words,
                              "cost_usd": cost}

            with ThreadPoolExecutor(max_workers=4) as pool:
                rows = list(pool.map(again, saved))
            write(out, rows, ["none", "always-on", "skill"])
            return
        setups, reps = STAGES[stage]
        shutil.copytree(ROOT / "skills" / "lucid-writer", plugin / "skills" / "lucid-writer",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (plugin / ".claude-plugin").mkdir()
        shutil.copy(ROOT / ".claude-plugin" / "plugin.json", plugin / ".claude-plugin")
        rules = "\n\n".join((ROOT / "hooks" / "rules" / f"{n}.md").read_text() for n in ("prose", "full"))

        def run(job):
            note, setup, model, rep = job
            ask = (f"one {note['section']} paragraph of about 200 words for a research article "
                   "from these notes. Return only the paragraph.\n\nNotes:\n"
                   + "\n".join(f"- {b}" for b in note["bullets"]))
            prompt = f"Use lucid-writer to write {ask}" if setup == "skill" else f"Write {ask}"
            extra = {"none": [], "always-on": ["--append-system-prompt", rules],
                     "skill": ["--plugin-dir", str(plugin), "--add-dir", str(plugin)]}[setup]
            text, cost, loaded = claude(prompt, model, workdir, extra)
            marked, words, judge_cost = judge(text, workdir)
            return {"note": note["id"], "setup": setup, "model": model, "rep": rep, "text": text,
                    "marked": marked, "words": words, "rate": 100 * len(marked) / words,
                    "skill_loaded": loaded, "cost_usd": cost + judge_cost}

        jobs = [(n, s, m, r) for n in notes for s in setups for m in MODELS for r in range(1, reps + 1)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(run, jobs))

    write(out, rows, setups)


def write(out, rows, setups):
    (out / "drafts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    with (out / "marked.tsv").open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["note", "setup", "model", "rep", "code", "sentence"])
        writer.writerows([r["note"], r["setup"], r["model"], r["rep"], m["code"], m["sentence"]]
                         for r in rows for m in r["marked"])
    figure(rows, setups, out / "fig_filler_per_note.png")
    means = {s: sum(r["rate"] for r in rows if r["setup"] == s) / sum(r["setup"] == s for r in rows)
             for s in setups}
    for s, value in means.items():
        change = "" if s == "none" or not means["none"] else f", reduction {1 - value / means['none']:.0%} (keep at {KEEP:.0%})"
        print(f"{s}: {value:.2f} per 100 words{change}")
    print(f"{len(rows)} drafts, cost at API rates ${sum(r['cost_usd'] for r in rows):.2f}")


if __name__ == "__main__":
    main()
