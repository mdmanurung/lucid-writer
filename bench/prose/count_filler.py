#!/usr/bin/env python3
"""Purpose: count lint.py filler flags in the saved rewrites of the 2026-11-13 pass.

Descriptive only, and separate from the paper run in ANALYSIS_PLAN.md.
Run:     uv run --quiet --no-project --with matplotlib bench/prose/count_filler.py
Inputs:  results/2026-11-13/{runs/noskill,runs-forced/skill_v2}  saved rewrites
         results/2026-11-13/judge_key.jsonl, judgements.jsonl     which runs have no rewrite
         ../../skills/lucid-writer/scripts/lint.py                the flag rules
Outputs: results/2026-12-08-filler/counts.tsv           one row per run
         results/2026-12-08-filler/flagged.tsv          each filler hit with its sentence
         results/2026-12-08-filler/fig_filler_by_item.png
"""

import csv
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "results" / "2026-11-13"
OUT = HERE / "results" / "2026-12-08-filler"
ARMS = {"noskill": ("runs/noskill", "no skill"), "skill_v2+forced": ("runs-forced/skill_v2", "skill forced")}
FILLER = ("contrast", "sales")  # message prefixes of the two filler families

sys.path.insert(0, str(HERE.parents[1] / "skills" / "lucid-writer" / "scripts"))
from lint import lint  # noqa: E402


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def main():
    assert any(x["message"].startswith("sales") for x in lint("A groundbreaking assay.")), "lint rules are inert"

    # Runs whose reply held no rewrite are excluded, as in ANALYSIS_PLAN.md row 7.
    notes = {r["id"]: r["note"] for r in read_jsonl(SOURCE / "judgements.jsonl")}
    no_rewrite = {
        (r["arm"], r["model"], r["task"], r["split"], r["rep"])
        for r in read_jsonl(SOURCE / "judge_key.jsonl")
        if notes[r["id"]].startswith("no rewrite")
    }

    runs, hits = [], []
    for arm, (folder, label) in ARMS.items():
        for run in sorted((SOURCE / folder).glob("*/*/*/rep_*")):
            split, model, task, rep = run.relative_to(SOURCE / folder).parts
            if (arm, model, task, split, rep) in no_rewrite:
                continue
            answer = run / "answer.md" if (run / "answer.md").exists() else run / "chat_answer.md"
            text = answer.read_text()
            style = [x for x in lint(text) if x["severity"] == "style"]
            filler = [x for x in style if x["message"].startswith(FILLER)]
            runs.append({"arm": label, "model": model, "item": f"{task} / {split}", "rep": rep,
                         "filler_flags": len(filler), "all_style_flags": len(style)})
            for x in filler:
                sentences = re.split(r"(?<=[.!?])\s+", text)
                sentence = next((s for s in sentences if x["match"].split(".")[0] in s), x["match"])
                hits.append({"arm": label, "run": str(run.relative_to(SOURCE)), "match": x["match"],
                             "sentence": " ".join(sentence.split())})

    OUT.mkdir(parents=True)
    for name, rows, fields in (("counts.tsv", runs, list(runs[0])), ("flagged.tsv", hits, ["arm", "run", "match", "sentence"])):
        with (OUT / name).open("w", newline="") as f:
            writer = csv.DictWriter(f, fields, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)

    # One panel per count column: share of runs with at least one flag, per item and arm.
    items = sorted({r["item"] for r in runs})
    plt.rcParams.update({"font.size": 7, "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(183 / 25.4, 90 / 25.4), sharey=True, sharex=True)
    for ax, column, title in zip(axes, ("filler_flags", "all_style_flags"), ("Filler flags", "All style flags")):
        for offset, marker, color, (_, label) in zip((-0.15, 0.15), "os", ("#777777", "#0072B2"), ARMS.values()):
            for y, item in enumerate(items):
                values = [r[column] > 0 for r in runs if r["item"] == item and r["arm"] == label]
                ax.plot(sum(values) / len(values), y + offset, marker, color=color, ms=4,
                        label=label if y == 0 else None)
        total = {label: [r[column] > 0 for r in runs if r["arm"] == label] for _, label in ARMS.values()}
        ax.set_title(f"{title}: " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in total.items()), fontsize=7)
        ax.set_xlim(-0.05, 1.05)
        ax.grid(axis="x", color="0.85", lw=0.3)
    fig.supxlabel("share of runs with ≥1 flag (up to 4 runs per point)", fontsize=7)
    axes[0].set_yticks(range(len(items)), items)
    axes[1].legend(loc="center left", bbox_to_anchor=(1, 0.5), frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig_filler_by_item.png", dpi=300)
    print(f"{len(runs)} runs, {len(no_rewrite)} no-rewrite packets excluded overall, {len(hits)} filler hits -> {OUT}")


if __name__ == "__main__":
    main()
