#!/usr/bin/env bash
# Build the zip to upload to claude.ai (Customize > Skills).
# It holds the skill folder only: no hooks, review agents or voice profile.
# Usage: bash scripts/build_skill_zip.sh [OUTPUT.zip]
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "${1:-$root/dist/lucid-writer-skill.zip}")
mkdir -p "$(dirname "$out")"
rm -f "$out"
(cd "$root/skills" && zip -qr "$out" lucid-writer -x '*__pycache__*')
unzip -l "$out" lucid-writer/SKILL.md >/dev/null
echo "$out"
