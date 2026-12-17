#!/usr/bin/env python3
"""Stage a clean native Antigravity plugin bundle from the repository checkout."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
TOP_DOCS = ("README.md", "LICENSE", "NOTICE.md", "SECURITY.md", "CITATION.cff")
HOOK_SCRIPTS = ("agy.js", "activate.js", "lib.js", "prompt.js")
SKILL_RENAMES = {
    "learn": "lucid-writer-learn",
    "rules": "lucid-writer-rules",
}


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _copy_tree(src_dir: Path, dst_dir: Path) -> None:
    for entry in sorted(src_dir.iterdir(), key=lambda p: p.name):
        if entry.is_dir():
            if entry.name in SKIP_DIRS:
                continue
            (dst_dir / entry.name).mkdir(parents=True, exist_ok=True)
            _copy_tree(entry, dst_dir / entry.name)
        elif entry.is_file():
            if entry.suffix in SKIP_SUFFIXES:
                continue
            _copy_file(entry, dst_dir / entry.name)


def write_plugin_zip(staged_dir: Path, zip_path: Path) -> Path:
    zip_out = zip_path.resolve()
    if zip_out.exists():
        raise FileExistsError(f"target zip already exists: {zip_out}; pick a new one")
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(staged_dir):
            dirnames.sort()
            for name in sorted(filenames):
                full = Path(dirpath) / name
                zf.write(full, full.relative_to(staged_dir).as_posix())
    return zip_out


def stage_agy(dest_dir: Path, zip_path: Path | None = None) -> Path:
    out = dest_dir.resolve()
    if out.name != "lucid-writer":
        raise ValueError(
            "target directory must be named lucid-writer "
            "(Antigravity keys plugins and PLUGIN_DATA by folder name)"
        )
    if out.exists():
        raise FileExistsError(f"target directory already exists: {out}; pick a new one")
    if zip_path is not None and zip_path.resolve().exists():
        raise FileExistsError(f"target zip already exists: {zip_path.resolve()}; pick a new one")

    claude_manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))

    out.mkdir(parents=True, exist_ok=True)

    agy_manifest = {
        "name": "lucid-writer",
        "version": claude_manifest["version"],
        "description": claude_manifest["description"],
        "author": {"name": "mdmanurung", "url": "https://github.com/mdmanurung"},
        "homepage": "https://mdmanurung.github.io/lucid-writer/",
        "repository": "https://github.com/mdmanurung/lucid-writer",
        "logo": "assets/logo.svg",
        "skills": ["./skills"],
    }
    (out / "plugin.json").write_text(json.dumps(agy_manifest, indent=2) + "\n", encoding="utf-8")

    _copy_file(ROOT / "assets" / "logo.svg", out / "assets" / "logo.svg")

    agy_hooks = {
        "lucid-writer": {
            "SessionStart": [
                {"type": "command", "command": "node ./hooks/agy.js session", "timeout": 30},
            ],
            "PreInvocation": [
                {"type": "command", "command": "node ./hooks/agy.js prompt", "timeout": 30},
            ],
        }
    }
    (out / "hooks.json").write_text(json.dumps(agy_hooks, indent=2) + "\n", encoding="utf-8")

    for rel in TOP_DOCS:
        _copy_file(ROOT / rel, out / rel)

    for name in HOOK_SCRIPTS:
        _copy_file(ROOT / "hooks" / name, out / "hooks" / name)

    for rule_file in sorted((ROOT / "hooks" / "rules").glob("*.md")):
        _copy_file(rule_file, out / "hooks" / "rules" / rule_file.name)

    for agent_file in sorted((ROOT / "agents").glob("*.md")):
        _copy_file(agent_file, out / "agents" / agent_file.name)

    for skill_dir in sorted((ROOT / "skills").iterdir(), key=lambda p: p.name):
        if not skill_dir.is_dir() or skill_dir.name in SKIP_DIRS:
            continue
        staged_name = SKILL_RENAMES.get(skill_dir.name, skill_dir.name)
        _copy_tree(skill_dir, out / "skills" / staged_name)
        if staged_name != skill_dir.name:
            skill_md = out / "skills" / staged_name / "SKILL.md"
            text = skill_md.read_text(encoding="utf-8")
            updated = re.sub(
                rf"(?m)^name:\s*{re.escape(skill_dir.name)}\s*$",
                f"name: {staged_name}",
                text,
                count=1,
            )
            skill_md.write_text(updated, encoding="utf-8")

    if zip_path is not None:
        write_plugin_zip(out, zip_path)

    return out


def self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        bad_dir = tmp_path / "wrong-name"
        try:
            stage_agy(bad_dir)
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError for wrong target directory name")

        out = tmp_path / "lucid-writer"
        zip_out = tmp_path / "lucid-writer-agy.zip"
        staged = stage_agy(out, zip_path=zip_out)
        assert staged == out.resolve()

        required = (
            "plugin.json",
            "hooks.json",
            "assets/logo.svg",
            "hooks/agy.js",
            "hooks/lib.js",
            "hooks/prompt.js",
            "hooks/rules/prose.md",
            "hooks/rules/full.md",
            "hooks/rules/voice-default.md",
            "agents/lucid-evidence-auditor.md",
            "agents/lucid-manuscript-preflight.md",
            "agents/lucid-skeptical-reviewer.md",
            "skills/lucid-writer/SKILL.md",
            "skills/lucid-writer-learn/SKILL.md",
            "skills/lucid-writer-rules/SKILL.md",
        )
        for rel in required:
            assert (staged / rel).is_file(), f"missing staged file: {rel}"

        assert not (staged / "hooks" / "hooks.json").exists(), "Claude hooks/hooks.json must not be staged"
        assert not (staged / "hooks" / "test.js").exists(), "hooks/test.js must not be staged"
        assert not list(staged.rglob("__pycache__")), "__pycache__ must not be staged"

        claude_v = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
        agy_m = json.loads((staged / "plugin.json").read_text(encoding="utf-8"))
        assert agy_m["version"] == claude_v
        assert agy_m["skills"] == ["./skills"]
        assert agy_m["logo"] == "assets/logo.svg"
        assert re.search(r"(?m)^name:\s*lucid-writer-learn\s*$", (staged / "skills" / "lucid-writer-learn" / "SKILL.md").read_text(encoding="utf-8"))
        assert re.search(r"(?m)^name:\s*lucid-writer-rules\s*$", (staged / "skills" / "lucid-writer-rules" / "SKILL.md").read_text(encoding="utf-8"))

        hooks_cfg = json.loads((staged / "hooks.json").read_text(encoding="utf-8"))
        assert hooks_cfg["lucid-writer"]["SessionStart"][0]["command"] == "node ./hooks/agy.js session"
        assert hooks_cfg["lucid-writer"]["PreInvocation"][0]["command"] == "node ./hooks/agy.js prompt"

        with zipfile.ZipFile(zip_out, "r") as zf:
            names = set(zf.namelist())
        for req in required:
            assert req in names, f"missing in zip: {req}"

        try:
            stage_agy(out)
        except FileExistsError:
            pass
        else:
            raise AssertionError("expected FileExistsError when target directory exists")

        try:
            write_plugin_zip(staged, zip_out)
        except FileExistsError:
            pass
        else:
            raise AssertionError("expected FileExistsError when target zip exists")

    print("stage_agy.py self-test passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", help="Destination path ending in /lucid-writer")
    parser.add_argument("--zip", dest="zip_path", help="Optional .zip output path")
    parser.add_argument("--self-test", action="store_true", help="Run staging self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if not args.target:
        parser.error("Usage: stage_agy.py <target-dir>/lucid-writer [--zip <path.zip>]")
    out = stage_agy(Path(args.target), zip_path=Path(args.zip_path) if args.zip_path else None)
    if args.zip_path:
        print(f"{out}\n{Path(args.zip_path).resolve()}")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
