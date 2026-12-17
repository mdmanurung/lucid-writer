#!/usr/bin/env python3
"""Check that a revision keeps the qualifiers of its source.

A qualifier that carries a design limit or uncertainty ("exploratory", "may",
"computed on the same runs") is part of the claim. This script finds such
phrases in SOURCE and reports each one missing from REVISED. It does not judge
whether the revision is right: an author may drop a hedge when the evidence changed.

Matching for built-in qualifiers compares occurrence counts and attributes drops
to the lowest-overlap SOURCE sentences (by word Jaccard similarity). With
--ledger, non-rejected rows in claims.csv require each qualifier (supporting
`a|b` synonym alternatives). With --parity, the script also screens for dropped
or introduced citations and numbers. Read the report as a screen, not a verdict.

Exit code: 1 when a ledger qualifier is missing from REVISED, 2 when an input file cannot
be read (so a mistyped path never looks like a blocked release), else 0.
Phrases from the built-in list are review flags only and never change the exit code.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
from pathlib import Path

csv.field_size_limit(10_000_000)

# Screening aid, not a rule (see references/patterns.md). A phrase here is a prompt to look,
# not proof that the revision is wrong. Edit the list; the matching code does not change.
QUALIFIERS = [
    # modal and epistemic
    "may", "might", "could", "appears", "appeared", "suggest", "suggests", "suggested",
    "possibly", "likely", "putative", "tentatively",
    # design limit
    "exploratory", "post hoc", "subgroup", "subgroups", "preliminary", "pilot", "in-sample",
    "computed on the same", "cross-sectional", "observational", "ex vivo", "in vitro",
    "in mice", "in this cohort",
    # statistical
    "non-significant", "not statistically significant", "detectably", "nominal", "unadjusted",
]

# Copied from bench/prose/score_prose.py (DASHES, normalise), then extended. Keep the dash
# map in step with that file.
DASHES = str.maketrans({"−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-"})
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def normalise(text: str) -> str:
    """Lower-case, unify dashes and quotes, and turn hyphens and whitespace into spaces.

    Each character maps to one character, so offsets in the result match the original text.
    """
    text = text.translate(DASHES).translate(QUOTES).replace("-", " ")
    text = "".join(c.lower() if len(c.lower()) == 1 else c for c in text)
    return re.sub(r"[^\S\n]", " ", text)


def phrase_regex(phrase: str) -> re.Pattern[str]:
    words = normalise(phrase).split()
    body = r"\s+".join(re.escape(w) for w in words)
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])")


ABBREVIATIONS = ("e.g", "i.e", "fig", "figs", "et al", "vs", "approx", "ca", "cf", "no", "eq")
MARKS = (". ", "? ", "! ", ".\n", "\n\n")


def is_boundary(text: str, i: int) -> bool:
    """A '. ' ends a sentence unless it follows a known abbreviation such as 'Fig' or 'e.g'."""
    if text[i] != ".":
        return True
    word = re.search(r"[A-Za-z.]+$", text[:i])
    return not (word and word.group().lower().strip(".") in ABBREVIATIONS)


def sentence_at(text: str, pos: int) -> str:
    start = 0
    for m in MARKS:
        i = text.rfind(m, 0, pos)
        while i != -1 and not is_boundary(text, i):
            i = text.rfind(m, 0, i)
        if i != -1:
            start = max(start, i + len(m))
    ends = []
    for m in MARKS:
        i = text.find(m, pos)
        while i != -1 and not is_boundary(text, i):
            i = text.find(m, i + 1)
        if i != -1:
            ends.append(i)
    end = min(ends) + 1 if ends else len(text)
    return " ".join(text[start:end].split())


def _word_set(sentence: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", normalise(sentence)) if len(w) >= 3}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def find_missing_from_list(source: str, revised: str) -> list[dict]:
    norm_source, norm_revised = normalise(source), normalise(revised)
    issues = []
    for phrase in QUALIFIERS:
        rx = phrase_regex(phrase)
        src_matches = list(rx.finditer(norm_source))
        if not src_matches:
            continue
        rev_matches = list(rx.finditer(norm_revised))
        if len(rev_matches) >= len(src_matches):
            continue
        if not rev_matches:
            for m in src_matches:
                issues.append({
                    "severity": "review",
                    "line": source.count("\n", 0, m.start()) + 1,
                    "message": f"qualifier dropped from revision: {sentence_at(source, m.start())}",
                    "match": source[m.start():m.end()],
                })
            continue
        rev_word_sets = [_word_set(sentence_at(revised, rm.start())) for rm in rev_matches]
        scored = []
        for m in src_matches:
            src_sent = sentence_at(source, m.start())
            src_words = _word_set(src_sent)
            best = max((_jaccard(src_words, rw) for rw in rev_word_sets), default=0.0)
            scored.append((best, m.start(), m, src_sent))
        scored.sort(key=lambda item: (item[0], item[1]))
        drop_n = len(src_matches) - len(rev_matches)
        for _, _, m, src_sent in scored[:drop_n]:
            issues.append({
                "severity": "review",
                "line": source.count("\n", 0, m.start()) + 1,
                "message": (
                    f"qualifier count reduced ({len(src_matches)} -> {len(rev_matches)}); "
                    f"qualifier dropped from revision: {src_sent}"
                ),
                "match": source[m.start():m.end()],
            })
    return sorted(issues, key=lambda i: i["line"])


def ledger_has_qualifiers_column(path: Path) -> bool:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return "qualifiers" in (csv.DictReader(fh).fieldnames or [])


def ledger_qualifiers(path: Path) -> list[tuple[str, int, str]]:
    """Return (claim_id, ledger line, qualifier) for every non-rejected claim."""
    found = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            line_no = reader.line_num  # last physical line of the record
            if (row.get("status") or "").strip().lower() == "rejected":
                continue
            for q in (row.get("qualifiers") or "").split(";"):
                if q.strip():
                    found.append(((row.get("claim_id") or "").strip(), line_no, q.strip()))
    return found


def find_missing_from_ledger(ledger: Path, revised: str) -> list[dict]:
    norm_revised = normalise(revised)
    issues = []
    for claim_id, line_no, qualifier in ledger_qualifiers(ledger):
        options = [opt.strip() for opt in qualifier.split("|") if opt.strip()]
        if not options:
            continue
        if not any(phrase_regex(opt).search(norm_revised) for opt in options):
            issues.append({
                "severity": "error",
                "line": 0,
                "message": f"ledger qualifier missing from revision: claim {claim_id} "
                           f"(ledger line {line_no}) must keep {qualifier!r}",
                "match": qualifier,
            })
    return issues


def _is_bracketed_interval(text: str, start: int, norm_inner: str) -> bool:
    parts = [p.strip() for p in re.split(r"\s*[-,]\s*", norm_inner) if p.strip()]
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return False
    low, high = int(parts[0]), int(parts[1])
    if low > high:
        return False
    clause = re.split(r"[.!?;(\n]", text[max(0, start - 50):start])[-1]
    if re.search(r"(?:\b(?:iqr|ci|range)\b|interquartile\s+range|confidence\s+interval)\s*[:=]?\s*$", clause, re.I):
        return True
    if low < high and re.search(
        r"\b(?:median|mean|iqr|ci|hr|or|rr|irr|estimate|hazard\s+ratio|odds\s+ratio|risk\s+ratio)\b",
        clause,
        re.I,
    ):
        m_est = re.search(r"(?<![A-Za-z\d.])(\d+(?:\.\d+)?)\s*%?\s*$", clause)
        if m_est and low <= float(m_est.group(1)) <= high:
            return True
    return False


def _extract_citations(text: str) -> tuple[set[str], str]:
    """Return (normalized citation tokens, text with citation spans blanked)."""
    tokens: set[str] = set()
    spans: list[tuple[int, int]] = []

    def add_span(m: re.Match[str], toks: list[str]) -> None:
        spans.append((m.start(), m.end()))
        for tok in toks:
            t = tok.strip()
            if t:
                tokens.add(t)

    # Pandoc bracketed citations [@a; @b]
    for m in re.finditer(r"\[[^\]\n]*@[A-Za-z0-9_:.#$%&+?<>~/-]+[^\]\n]*\]", text):
        keys = re.findall(r"@([A-Za-z0-9_:.#$%&+?<>~/-]+)", m.group(0))
        add_span(m, [f"@{k}" for k in keys])

    # LaTeX \cite{a,b} / \citep{...} / \citet{...}
    for m in re.finditer(r"\\cite[a-zA-Z*]*\{([^}]+)\}", text):
        keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
        add_span(m, [f"cite:{k}" for k in keys])

    # Bracketed numeric citations [12] or [12–15, 18]
    for m in re.finditer(r"\[(\d+(?:\s*[-–—,]\s*\d+)*)\]", text):
        norm_inner = m.group(1).translate(DASHES)
        if _is_bracketed_interval(text, m.start(), norm_inner):
            continue
        expanded: list[str] = []
        for part in norm_inner.split(","):
            part = part.strip()
            if "-" in part:
                a_s, b_s = [x.strip() for x in part.split("-", 1)]
                if a_s.isdigit() and b_s.isdigit() and 0 < int(b_s) - int(a_s) <= 50:
                    expanded.extend(f"[{n}]" for n in range(int(a_s), int(b_s) + 1))
                else:
                    expanded.append(f"[{part}]")
            elif part:
                expanded.append(f"[{part}]")
        add_span(m, expanded)

    # Author-year citations (Smith et al., 2020)
    for m in re.finditer(r"([A-Z][A-Za-z'-]+\s+et\s+al\.,?\s*(?:19|20)\d{2}[a-z]?)", text):
        normalized = re.sub(r"\s+", " ", m.group(1).replace(",", "").strip())
        add_span(m, [normalized])

    # DOIs
    for m in re.finditer(r"\b(10\.\d{4,9}/[^\s)\];,\"']+)", text):
        add_span(m, [m.group(1).rstrip(".")])

    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            if chars[i] != "\n":
                chars[i] = " "
    return tokens, "".join(chars)


def _extract_numbers(text: str) -> dict[str, list[int]]:
    cleaned = text.translate(DASHES)
    cleaned = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", cleaned)
    nums: dict[str, list[int]] = {}
    for m in re.finditer(r"(?<![A-Za-z\d.])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?![A-Za-z\d]|\.\d)", cleaned):
        tok = m.group(0)
        nums.setdefault(tok, []).append(cleaned.count("\n", 0, m.start()) + 1)
    return nums


def check_parity(source: str, revised: str) -> list[dict]:
    issues: list[dict] = []
    src_cites, src_stripped = _extract_citations(source)
    rev_cites, rev_stripped = _extract_citations(revised)
    for tok in sorted(src_cites - rev_cites):
        issues.append({
            "severity": "review",
            "line": 0,
            "message": f"citation dropped from revision: {tok}",
            "match": tok,
        })
    for tok in sorted(rev_cites - src_cites):
        issues.append({
            "severity": "review",
            "line": 0,
            "message": f"new citation introduced in revision; verify it was not invented: {tok}",
            "match": tok,
        })

    src_nums = _extract_numbers(src_stripped)
    rev_nums = _extract_numbers(rev_stripped)
    for num, lines in sorted(src_nums.items(), key=lambda kv: (kv[1][0], kv[0])):
        if num not in rev_nums:
            issues.append({
                "severity": "review",
                "line": lines[0],
                "message": f"number dropped or altered in revision: {num}",
                "match": num,
            })
        elif len(rev_nums[num]) < len(lines):
            issues.append({
                "severity": "review",
                "line": lines[len(rev_nums[num])],
                "message": f"number occurrence count reduced ({len(lines)} -> {len(rev_nums[num])}) in revision: {num}",
                "match": num,
            })
    for num, lines in sorted(rev_nums.items(), key=lambda kv: (kv[1][0], kv[0])):
        if num not in src_nums:
            issues.append({
                "severity": "review",
                "line": lines[0],
                "message": f"new number introduced in revision; verify against source evidence: {num}",
                "match": num,
            })
    return issues


def check(source: str, revised: str, ledger: Path | None = None, parity: bool = False) -> list[dict]:
    issues = find_missing_from_list(source, revised)
    if parity:
        issues = issues + check_parity(source, revised)
    if ledger is not None:
        issues = find_missing_from_ledger(ledger, revised) + issues
    return issues


def self_test() -> int:
    failures = []

    def expect(name: str, ok: bool) -> None:
        if not ok:
            failures.append(name)

    src = "The effect was seen in an exploratory subgroup. It may reflect dosing."
    got = check(src, "The effect was seen in a subgroup. It may reflect dosing.")
    expect("exploratory dropped is flagged",
           [i["match"] for i in got] == ["exploratory"] and got[0]["severity"] == "review")
    expect("may kept is not flagged", not any(i["match"] == "may" for i in got))
    expect("flag carries sentence", "exploratory subgroup" in got[0]["message"])

    expect("dismay is not may", check("The dismay was clear.", "The tone was clear.") == [])
    expect("whole word only: mayor", check("The mayor spoke.", "The mayor spoke.") == [])
    expect("en dash matches hyphen and space",
           check("A post–hoc test.", "A post hoc test.") == []
           and check("A post-hoc test.", "A post–hoc test.") == [])
    expect("curly case and line wrap",
           check("Computed on the same\nruns.", "COMPUTED ON THE SAME runs.") == [])

    with tempfile.TemporaryDirectory() as tmp:
        ledger = Path(tmp) / "claims.csv"
        ledger.write_text(
            "claim_id,claim,class,evidence,scope,inference_ceiling,status,location,notes,qualifiers\n"
            "C001,x,INFERENCE,e,s,ASSOCIATIVE,supported,l,,computed on the same runs; may\n"
            "C002,y,INFERENCE,e,s,ASSOCIATIVE,rejected,l,,gone\n",
            encoding="utf-8",
        )
        got = check("R2 was high.", "R2 was high and may generalise.", ledger)
        expect("ledger qualifier dropped is an error",
               len(got) == 1 and got[0]["severity"] == "error" and "C001" in got[0]["message"])
        expect("rejected claim is skipped", not any("C002" in i["message"] for i in got))
        expect("ledger qualifiers kept",
               check("R2.", "R2 computed on the same runs; it may fail.", ledger) == [])

    expect("abbreviation keeps the sentence whole",
           "e.g. foo may bar" in check("Fig. 2 e.g. foo may bar.", "x.")[0]["message"])
    expect("decimal does not split",
           "p = 0.03, it may" in check("p = 0.03, it may help.", "x.")[0]["message"])
    with tempfile.TemporaryDirectory() as tmp:
        multi = Path(tmp) / "claims.csv"
        multi.write_text(
            "claim_id,claim,class,evidence,scope,inference_ceiling,status,location,notes,qualifiers\n"
            'C1,"a\nb",INFERENCE,e,s,ASSOCIATIVE,supported,l,,may\n'
            "C2,y,INFERENCE,e,s,ASSOCIATIVE,supported,l,,exploratory\n", encoding="utf-8")
        got = {i["match"]: i["message"] for i in check("x", "y", multi)}
        expect("ledger line is the physical line", "ledger line 4" in got.get("exploratory", ""))
        expect("column check", ledger_has_qualifiers_column(multi))

    # Partial count drop: two 'may's in source, one kept in revised -> flags the sentence that lost 'may'.
    two_para = "In this cohort, IL-6 may delay recovery.\n\nIn mice, TNF may reflect stress."
    one_para = "In this cohort, IL-6 delays recovery.\n\nIn mice, TNF may reflect stress."
    partial_hits = check(two_para, one_para)
    expect("partial count drop flags line 1",
           len(partial_hits) == 1 and partial_hits[0]["line"] == 1 and "2 -> 1" in partial_hits[0]["message"])

    # Ledger '|' synonym alternatives.
    with tempfile.TemporaryDirectory() as tmp:
        syn_ledger = Path(tmp) / "claims.csv"
        syn_ledger.write_text(
            "claim_id,claim,class,evidence,scope,inference_ceiling,status,location,notes,qualifiers\n"
            "C1,x,INFERENCE,e,s,ASSOCIATIVE,supported,l,,may|might; exploratory|pilot\n",
            encoding="utf-8",
        )
        expect("ledger pipe alternatives satisfied", check("x", "In this pilot, X might help.", syn_ledger) == [])

    # Parity check: numbers and citations.
    p_src = "Of 1,180 households, 26% had fever [@smith2020] [12-14]."
    p_ok = "Of 1180 households, 26% had fever [@smith2020] [12, 13, 14]."
    expect("parity passes comma-normalized number and expanded citations", check(p_src, p_ok, parity=True) == [])
    p_bad = "Of 1180 households, 27% had fever [99]."
    p_hits = check(p_src, p_bad, parity=True)
    p_msgs = " ".join(h["message"] for h in p_hits)
    expect("parity catches dropped/altered numbers and citations",
           "dropped or altered in revision: 26" in p_msgs
           and "new number introduced in revision" in p_msgs
           and "citation dropped from revision: @smith2020" in p_msgs
           and "new citation introduced in revision" in p_msgs)

    expect("bracketed interval not treated as citation",
           check("Median stay was 18 [12, 27] days (IQR [4–11]).",
                 "Median stay was 18 (12–27) days (IQR 4–11).", parity=True) == [])
    iv_hits = check("Median stay was 18 [12, 27] days.", "Median stay was 18 [12, 25] days.", parity=True)
    iv_msgs = " ".join(h["message"] for h in iv_hits)
    expect("bracketed interval number changes flagged as numbers",
           "dropped or altered in revision: 27" in iv_msgs
           and "new number introduced in revision; verify against source evidence: 25" in iv_msgs
           and "citation" not in iv_msgs)
    dup_hits = check("Response was 26% in arm A and 26% in arm B.", "Response was 26% in arm A.", parity=True)
    expect("duplicate number drop flagged",
           len(dup_hits) == 1 and "2 -> 1" in dup_hits[0]["message"] and dup_hits[0]["match"] == "26")

    if failures:
        print("Self-test failed:", failures)
        return 1
    print("qualifier_check self-test OK")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("source", nargs="?", type=Path)
    p.add_argument("revised", nargs="?", type=Path)
    p.add_argument("--ledger", type=Path, help="claims.csv with a qualifiers column")
    p.add_argument("--parity", action="store_true", help="also check number and citation parity")
    p.add_argument("--json", action="store_true")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        return self_test()
    if a.source is None or a.revised is None:
        p.error("SOURCE and REVISED are required unless --self-test is used")

    def read(f):
        raw = f.read_bytes()
        if b"\0" in raw[:8192] or raw[:4] == b"PK\x03\x04" or raw[:5] == b"%PDF-":
            raise OSError(f"{f} is not plain text; convert it first, e.g. pandoc {f.name} -t gfm -o {f.stem}.md")
        return raw.decode("utf-8", errors="replace")
    try:
        source, revised = read(a.source), read(a.revised)
        issues = check(source, revised, a.ledger, parity=a.parity)
        no_column = a.ledger is not None and not ledger_has_qualifiers_column(a.ledger)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"qualifier_check: cannot read input: {exc}", file=sys.stderr)
        return 2
    if no_column:
        print(f"note: {a.ledger} has no `qualifiers` column, so no ledger qualifiers were checked.",
              file=sys.stderr)
    if a.json:
        print(json.dumps(issues, indent=2))
    elif not issues:
        print("No dropped qualifiers found.")
    else:
        for x in issues:
            where = f"line {x['line']}" if x["line"] else "ledger"
            print(f"[{x['severity']}] {where}: {x['message']} ({x['match']!r})")
        errors = sum(x["severity"] == "error" for x in issues)
        print(f"\n{len(issues)} flag(s), {errors} error(s). Review each: dropping a hedge is "
              "right only when the evidence changed.")
    return 1 if any(x["severity"] == "error" for x in issues) else 0


if __name__ == "__main__":
    sys.exit(main())
