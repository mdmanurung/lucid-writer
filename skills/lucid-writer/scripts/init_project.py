#!/usr/bin/env python3
"""Initialize lightweight .lucid-writer state without overwriting existing files."""

from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

TEMPLATE_MAP = {
    "project-brief.md": "brief.md",
    "claim-evidence-ledger.csv": "claims.csv",
    "extended-outline.md": "outline.md",
    "decisions.md": "decisions.md",
    "review-log.md": "review.md",
}


def init_state(project: Path, force: bool = False, with_evidence: bool = False) -> tuple[Path, list[str], list[str]]:
    state_dir = project.resolve() / ".lucid-writer"
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    state_dir.mkdir(parents=True, exist_ok=True)

    mapping = dict(TEMPLATE_MAP)
    if with_evidence:
        mapping["evidence.csv"] = "evidence.csv"

    created = []
    skipped = []
    for src_name, dst_name in mapping.items():
        src = assets_dir / src_name
        dst = state_dir / dst_name
        if dst.exists() and not force:
            skipped.append(dst_name)
            continue
        shutil.copyfile(src, dst)
        created.append(dst_name)
    return state_dir, created, skipped


def self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp)
        state_dir, created, skipped = init_state(proj)
        assert sorted(created) == sorted(TEMPLATE_MAP.values())
        assert skipped == []
        assert not (state_dir / "evidence.csv").exists()

        brief = state_dir / "brief.md"
        brief.write_text("custom brief\n", encoding="utf-8")
        _, created2, skipped2 = init_state(proj, force=False, with_evidence=True)
        assert brief.read_text(encoding="utf-8") == "custom brief\n"
        assert "brief.md" in skipped2
        assert created2 == ["evidence.csv"]
        assert (state_dir / "evidence.csv").read_text(encoding="utf-8").startswith("claim_id,evidence_id,")

        _, created3, skipped3 = init_state(proj, force=True, with_evidence=False)
        assert sorted(created3) == sorted(TEMPLATE_MAP.values())
        assert skipped3 == []
        assert brief.read_text(encoding="utf-8") != "custom brief\n"

    print("init_project self-test OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?", default=".", help="Project directory")
    parser.add_argument("--force", action="store_true", help="Overwrite existing state files")
    parser.add_argument("--with-evidence", action="store_true", help="Also create evidence.csv template")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    state_dir, created, skipped = init_state(Path(args.project), force=args.force, with_evidence=args.with_evidence)
    print(f"Lucid Writer state: {state_dir}")
    if created:
        print("Created: " + ", ".join(created))
    if skipped:
        print("Kept existing: " + ", ".join(skipped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
