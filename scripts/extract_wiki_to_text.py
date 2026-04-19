#!/usr/bin/env python3
"""
Extract wiki markdown pages into flat text for vector-store indexing.

Strips YAML frontmatter and emits <slug>.txt per page. Drops link-ref
frontmatter fields (id, type, domain, protocols, concepts, updated) and
keeps the body prose. If body is thin (<500 words), falls back to
including selected prose frontmatter fields (athlete_profile, scenario,
summary, key_decision_points, expected_outcomes, equipment_required).

Usage:
    python scripts/extract_wiki_to_text.py \\
        --input wiki/examples \\
        --output build/examples

    # Dry run (count + word stats, no writes):
    python scripts/extract_wiki_to_text.py --input wiki/examples --dry-run
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("PyYAML required: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)

LINK_REF_FIELDS = {
    "id", "type", "domain", "domains", "sport",
    "protocols", "concepts", "frameworks", "principles",
    "contraindications", "key_papers", "related_concepts",
    "applies_to", "contradicts", "contradictions",
    "concepts_established", "concepts_supported",
    "key_contributions", "components",
    "synonyms", "evidence_level", "status",
    "acquisition_status", "file_path", "doi", "tier",
    "authors", "year", "journal", "affiliation",
    "primary_domains", "updated", "difficulty",
    "field_applicable", "equipment_required", "source",
    "risk_level", "limitations", "gaps",
}

PROSE_FIELDS = [
    "title",
    "summary",
    "athlete_profile",
    "scenario",
    "duration",
    "condition",
    "intervention",
    "effect",
    "recommendation",
    "key_decision_points",
    "expected_outcomes",
    "three_questions",
]

THIN_BODY_THRESHOLD = 500


def parse(md_text: str) -> tuple[dict, str]:
    m = FRONTMATTER_RE.match(md_text)
    if not m:
        return {}, md_text
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}
    return fm, m.group(2)


def prose_from_frontmatter(fm: dict, include_fields: list[str]) -> str:
    chunks: list[str] = []
    for key in include_fields:
        if key not in fm or fm[key] in (None, "", [], {}):
            continue
        val = fm[key]
        label = key.replace("_", " ").title()
        if isinstance(val, str):
            chunks.append(f"{label}: {val.strip()}")
        elif isinstance(val, list):
            items = [f"- {str(v).strip()}" for v in val if v]
            if items:
                chunks.append(f"{label}:\n" + "\n".join(items))
        elif isinstance(val, dict):
            sub = [f"- {k}: {str(v).strip()}" for k, v in val.items() if v]
            if sub:
                chunks.append(f"{label}:\n" + "\n".join(sub))
    return "\n\n".join(chunks)


def extract(md_text: str) -> str:
    fm, body = parse(md_text)
    title = (fm.get("title") or "").strip()
    body = body.strip()

    parts: list[str] = []
    if title:
        parts.append(f"# {title}\n")

    word_count = len(body.split())
    if word_count < THIN_BODY_THRESHOLD:
        fm_prose = prose_from_frontmatter(
            fm,
            [f for f in PROSE_FIELDS if f != "title"],
        )
        if fm_prose:
            parts.append(fm_prose)

    if body:
        parts.append(body)

    return "\n\n".join(parts).strip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Directory of .md files")
    ap.add_argument("--output", help="Output directory for .txt files")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--recursive", action="store_true",
                    help="Walk subdirectories and preserve structure in output")
    args = ap.parse_args()

    in_dir = Path(args.input)
    if not in_dir.is_dir():
        print(f"not a directory: {in_dir}", file=sys.stderr)
        return 1

    md_files = sorted(in_dir.rglob("*.md") if args.recursive else in_dir.glob("*.md"))
    if not md_files:
        print(f"no .md files in {in_dir}", file=sys.stderr)
        return 1

    out_dir = Path(args.output) if args.output else None
    if out_dir and not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    total_words = 0
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        out = extract(text)
        words = len(out.split())
        total_words += words
        rel = md.relative_to(in_dir).with_suffix(".txt")
        if args.dry_run:
            print(f"{rel}: {words} words")
            continue
        if out_dir is None:
            print(f"(no --output given, skipping write for {rel})")
            continue
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out, encoding="utf-8")
        print(f"wrote {dest} ({words} words)")

    print(f"\n{len(md_files)} files, {total_words} total words")
    return 0


if __name__ == "__main__":
    sys.exit(main())
