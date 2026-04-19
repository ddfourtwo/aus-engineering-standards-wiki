#!/usr/bin/env python3
"""
Scaffold a new knowledge wiki from config.yaml.

Creates:
  - wiki/domains/<slug>.md stubs
  - wiki/concepts/<slug>/  dirs
  - corpus/downloads/<slug>/  dirs
  - graph/domains.jsonld
  - Updates graph/context.jsonld @vocab and node prefix

Safe to re-run: skips files/dirs that already exist.

Usage:
    python3 scripts/init_project.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_loader as cfg

TODAY = __import__("datetime").date.today().isoformat()


def stub_domain_page(slug: str, project_name: str) -> str:
    return f"""\
---
type: domain
id: {slug}
title: {slug.replace("-", " ").title()}
summary: |
  TODO: describe this domain.
concepts: []
frameworks: []
principles: []
key_papers: []
key_researchers: []
gaps: []
updated: {TODAY}
---

## Summary

TODO

## Key Concepts

## Frameworks

## Training Principles

## Protocols

## Key Papers

## Researchers

## Open Questions / Gaps
"""


def make_context(vocab_url: str, prefix: str) -> dict:
    """Return a context.jsonld dict with the project's vocab_url and prefix."""
    abbrev = prefix.rstrip(":")
    return {
        "@context": {
            "@version": 1.1,
            "@vocab": vocab_url,
            "schema": "https://schema.org/",
            "dcterms": "http://purl.org/dc/terms/",
            "bibo": "http://purl.org/ontology/bibo/",
            "cito": "http://purl.org/spar/cito/",
            "fabio": "http://purl.org/spar/fabio/",
            "skos": "http://www.w3.org/2004/02/skos/core#",
            abbrev: vocab_url,
            "Paper": "fabio:Expression",
            "Concept": "skos:Concept",
            "Researcher": "schema:Person",
            "Framework": f"{abbrev}:Framework",
            "TrainingPrinciple": f"{abbrev}:TrainingPrinciple",
            "Contraindication": f"{abbrev}:Contraindication",
            "Domain": "skos:ConceptScheme",
            "EvidenceLevel": f"{abbrev}:EvidenceLevel",
            "Protocol": f"{abbrev}:Protocol",
            "title": "dcterms:title",
            "description": "dcterms:description",
            "domains": {"@id": f"{abbrev}:domain", "@type": "@id", "@container": "@set"},
            "evidenceLevel": {"@id": f"{abbrev}:evidenceLevel", "@type": "@id"},
            "synonyms": {"@id": "skos:altLabel", "@container": "@set"},
            "status": f"{abbrev}:status",
            "components": {"@id": f"{abbrev}:components", "@type": "@id", "@container": "@list"},
            "appliesTo": {"@id": f"{abbrev}:appliesTo", "@type": "@id", "@container": "@set"},
            "condition": f"{abbrev}:condition",
            "intervention": f"{abbrev}:intervention",
            "riskLevel": f"{abbrev}:riskLevel",
            "effect": f"{abbrev}:effect",
            "recommendation": f"{abbrev}:recommendation",
            "supportingPapers": {"@id": f"{abbrev}:supportingPapers", "@type": "@id", "@container": "@set"},
            "establishes": "cito:establishes",
            "contradicts": "cito:disputes",
            "extends": "cito:extends",
            "conflictsWith": f"{abbrev}:conflictsWith",
            "autoregulation": f"{abbrev}:autoregulation",
            "fieldApplicable": f"{abbrev}:fieldApplicable",
            "equipmentRequired": {"@id": f"{abbrev}:equipmentRequired", "@container": "@list"},
        }
    }


def make_domains_jsonld(domain_slugs: list[str], prefix: str, vocab_url: str) -> dict:
    abbrev = prefix.rstrip(":")
    nodes = []
    for slug in domain_slugs:
        nodes.append({
            "@id": f"{abbrev}:domain/{slug}",
            "@type": "Domain",
            "title": slug.replace("-", " ").title(),
            "description": f"TODO: describe the {slug} domain.",
        })
    return {
        "@context": "./context.jsonld",
        "@graph": nodes,
    }


def make_evidence_levels_jsonld(prefix: str) -> dict:
    abbrev = prefix.rstrip(":")
    levels = [
        ("systematic-review-meta-analysis", 1, "Systematic Review / Meta-Analysis",
         "Systematic synthesis of multiple studies with quantitative pooling. Highest level of evidence."),
        ("rct", 2, "Randomized Controlled Trial",
         "Experimental study with random allocation. Gold standard for causation."),
        ("prospective-cohort", 3, "Prospective Cohort Study",
         "Observational study following a defined group over time."),
        ("cross-sectional", 4, "Cross-Sectional Study",
         "Observational study measuring exposure and outcome at a single point in time."),
        ("narrative-review", 5, "Narrative Review / Consensus Statement",
         "Expert-authored synthesis without systematic search methodology."),
        ("theoretical-model", 6, "Theoretical Model",
         "Mathematical or conceptual framework. Generates testable hypotheses."),
        ("case-study", 7, "Case Study",
         "Detailed report of a single subject or small group. Lowest generalizability."),
    ]
    return {
        "@context": "./context.jsonld",
        "@graph": [
            {"@id": f"{abbrev}:evidence/{slug}", "@type": "EvidenceLevel",
             "title": title, "description": desc, "rank": rank}
            for slug, rank, title, desc in levels
        ],
    }


def main() -> int:
    conf = cfg.load()
    root = cfg.project_root()
    domain_slugs = cfg.domains()
    prefix = cfg.node_prefix()
    vocab_url = conf.get("project", {}).get("vocab_url", "https://example.com/kg/")
    project_name = conf.get("project", {}).get("name", "Knowledge Base")

    if not domain_slugs:
        print("No domains configured in config.yaml. Add at least one domain and re-run.")
        return 1

    print(f"Initializing '{project_name}' with {len(domain_slugs)} domains: {', '.join(domain_slugs)}")

    created = 0

    # wiki/domains/<slug>.md
    for slug in domain_slugs:
        p = root / "wiki" / "domains" / f"{slug}.md"
        if not p.exists():
            p.write_text(stub_domain_page(slug, project_name))
            print(f"  created {p.relative_to(root)}")
            created += 1

    # wiki/concepts/<slug>/
    for slug in domain_slugs:
        d = root / "wiki" / "concepts" / slug
        d.mkdir(parents=True, exist_ok=True)
        gk = d / ".gitkeep"
        if not gk.exists():
            gk.touch()
            created += 1

    # corpus/downloads/<slug>/
    corpus = cfg.corpus_path()
    for slug in domain_slugs:
        d = corpus / "downloads" / slug
        d.mkdir(parents=True, exist_ok=True)
        gk = d / ".gitkeep"
        if not gk.exists():
            gk.touch()
            created += 1

    # graph/context.jsonld
    ctx_path = root / "graph" / "context.jsonld"
    ctx_path.write_text(json.dumps(make_context(vocab_url, prefix), indent=2) + "\n")
    print(f"  wrote graph/context.jsonld (prefix={prefix}, vocab={vocab_url})")
    created += 1

    # graph/domains.jsonld
    dom_path = root / "graph" / "domains.jsonld"
    dom_path.write_text(json.dumps(make_domains_jsonld(domain_slugs, prefix, vocab_url), indent=2) + "\n")
    print(f"  wrote graph/domains.jsonld ({len(domain_slugs)} domains)")
    created += 1

    # graph/evidence-levels.jsonld
    ev_path = root / "graph" / "evidence-levels.jsonld"
    if not ev_path.exists():
        ev_path.write_text(json.dumps(make_evidence_levels_jsonld(prefix), indent=2) + "\n")
        print(f"  wrote graph/evidence-levels.jsonld")
        created += 1

    # wiki/index.md stub
    idx = root / "wiki" / "index.md"
    if not idx.exists():
        domain_rows = "".join(
            f"| [{s.replace('-', ' ').title()}](domains/{s}.md) | TODO | {TODAY} |\n"
            for s in domain_slugs
        )
        idx.write_text(f"""\
# Wiki Index

_Last updated: {TODAY} — 0 pages_

## Domains
| Page | Summary | Updated |
|------|---------|---------|
{domain_rows}
## Concepts
| Page | Domain | Evidence | Updated |
|------|--------|----------|---------|

## Frameworks
| Page | Domain | Evidence | Updated |
|------|--------|----------|---------|

## Principles
| Page | Domain | Evidence | Updated |
|------|--------|----------|---------|

## Protocols
| Page | Domain | Field-applicable | Updated |
|------|--------|-----------------|---------|

## Examples
| Page | Domain | Updated |
|------|--------|---------|

## Contraindications
| Page | Risk | Updated |
|------|------|---------|
""")
        print(f"  created wiki/index.md")
        created += 1

    # wiki/log.md stub
    log = root / "wiki" / "log.md"
    if not log.exists():
        log.write_text(f"""\
# Wiki Log

## [{TODAY}] init | Project initialized
- Domains: {', '.join(domain_slugs)}
""")
        print(f"  created wiki/log.md")
        created += 1

    print(f"\nDone: {created} items created/updated.")
    print("\nNext steps:")
    print("  1. Edit wiki/domains/<slug>.md to describe each domain")
    print("  2. Start ingesting sources: python3 scripts/curate.py search '<topic>'")
    print("  3. Add wiki pages for concepts, frameworks, protocols as you ingest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
