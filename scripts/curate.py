#!/usr/bin/env python3
"""
Knowledge Base Corpus Curation CLI

Subcommands:
    curate search <query> [--oa-only] [--limit N] [--abstract]
    curate fetch <doi> --domain <domain> [--filename <name>]
    curate add <pdf_path> --domain <domain>
    curate coverage [domain]

Usage:
    python3 scripts/curate.py search "interval training fatigue" --oa-only
    python3 scripts/curate.py fetch 10.1007/s40279-020-01378-6 --domain my-domain
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_loader as cfg

POLITE_EMAIL = cfg.polite_email()
DOMAINS = cfg.domains()
CORPUS_ROOT = cfg.corpus_path()
DOWNLOAD_DIR = CORPUS_ROOT / "downloads"


class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


def colored(text: str, color: str) -> str:
    return f"{color}{text}{Colors.END}"


def _decode_abstract(inverted_index: Optional[dict]) -> Optional[str]:
    if not inverted_index:
        return None
    try:
        words = sorted(
            ((pos, word) for word, positions in inverted_index.items() for pos in positions),
            key=lambda x: x[0],
        )
        return " ".join(word for _, word in words)
    except Exception:
        return None


def search_papers(query: str, domain: Optional[str] = None, limit: int = 20,
                  oa_only: bool = False, show_abstracts: bool = False):
    """Search OpenAlex for papers. Free, no API key required."""
    print(colored(f"\n=== OpenAlex Search: '{query}' ===\n", Colors.HEADER))

    params = {
        "search": query,
        "per-page": str(limit),
        "sort": "relevance_score:desc",
        "mailto": POLITE_EMAIL,
    }
    if oa_only:
        params["filter"] = "is_oa:true"

    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"mailto:{POLITE_EMAIL}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        print(colored(f"Search failed: {e}", Colors.RED))
        return

    results = data.get("results", [])
    if not results:
        print(colored("No results found.", Colors.YELLOW))
        return

    print(f"{'#':<3} {'Year':<6} {'Cited':<7} {'OA':<4} {'Title'}")
    print("-" * 100)
    for i, work in enumerate(results, 1):
        title = work.get("title", "No title") or "No title"
        year = work.get("publication_year", "?")
        cited = work.get("cited_by_count", 0)
        oa = "yes" if work.get("open_access", {}).get("is_oa") else "no"
        doi = work.get("doi", "")
        doi_short = doi.replace("https://doi.org/", "") if doi else "no DOI"
        authors = work.get("authorships", [])
        first_author = authors[0]["author"]["display_name"].split()[-1] if authors else "?"
        print(f"{i:<3} {str(year):<6} {str(cited):<7} {oa:<4} {title[:70]}")
        print(f"    {first_author} et al. | DOI: {doi_short}")
        if show_abstracts:
            abstract = _decode_abstract(work.get("abstract_inverted_index"))
            if abstract:
                words = abstract.split()
                line, lines = [], []
                for w in words:
                    if sum(len(x) + 1 for x in line) + len(w) > 92:
                        lines.append("    " + " ".join(line))
                        line = [w]
                    else:
                        line.append(w)
                if line:
                    lines.append("    " + " ".join(line))
                print(colored("\n".join(lines), Colors.CYAN))
            else:
                print(colored("    [no abstract available]", Colors.YELLOW))
        print()

    out_path = Path("/tmp/kb_search_results.json")
    out_path.write_text(json.dumps([
        {
            "title": w.get("title"),
            "year": w.get("publication_year"),
            "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
            "cited_by_count": w.get("cited_by_count", 0),
            "is_oa": w.get("open_access", {}).get("is_oa", False),
            "oa_url": w.get("open_access", {}).get("oa_url"),
            "authors": [a["author"]["display_name"] for a in w.get("authorships", [])[:5]],
            "abstract": _decode_abstract(w.get("abstract_inverted_index")),
        }
        for w in results
    ], indent=2))
    print(colored(f"Full results saved to {out_path}", Colors.CYAN))


def fetch_paper(doi: str, domain: str, filename: Optional[str] = None):
    """Download a paper PDF via Unpaywall (free, no API key required)."""
    print(colored(f"\n=== Fetching DOI: {doi} ===\n", Colors.HEADER))

    if domain not in DOMAINS:
        print(colored(f"Invalid domain '{domain}'. Valid: {', '.join(DOMAINS)}", Colors.RED))
        return

    doi_clean = doi.replace("https://doi.org/", "").strip()
    doi_encoded = urllib.parse.quote(doi_clean, safe="")
    url = f"https://api.unpaywall.org/v2/{doi_encoded}?email={POLITE_EMAIL}"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"mailto:{POLITE_EMAIL}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        print(colored(f"Unpaywall lookup failed: {e}", Colors.RED))
        return

    title = data.get("title", "Unknown title")
    oa_status = data.get("oa_status", "unknown")
    best_loc = data.get("best_oa_location") or {}
    pdf_url = best_loc.get("url_for_pdf") or best_loc.get("url")

    print(f"Title:     {title}")
    print(f"OA status: {oa_status}")
    print(f"PDF URL:   {pdf_url or 'not available'}")
    print()

    if not pdf_url:
        print(colored("No open-access PDF found via Unpaywall.", Colors.YELLOW))
        print(f"  Purchase or request from author: https://doi.org/{doi_clean}")
        return

    domain_dir = DOWNLOAD_DIR / domain
    domain_dir.mkdir(parents=True, exist_ok=True)

    if filename:
        out_name = filename if filename.endswith(".pdf") else filename + ".pdf"
    else:
        slug = re.sub(r"[^\w\-]", "_", doi_clean)[:60]
        out_name = f"{slug}.pdf"

    out_path = domain_dir / out_name
    if out_path.exists():
        print(colored(f"Already exists: {out_path}", Colors.CYAN))
        return

    print(f"Downloading to: {out_path}")
    result = subprocess.run(
        ["curl", "-L", "-o", str(out_path), "-A", f"mailto:{POLITE_EMAIL}", pdf_url],
        capture_output=True,
        timeout=120,
    )

    if result.returncode == 0 and out_path.exists() and out_path.stat().st_size > 10_000:
        size_kb = out_path.stat().st_size / 1024
        print(colored(f"Downloaded ({size_kb:.0f} KB): {out_path}", Colors.GREEN))
        print(f"\nNext: python3 scripts/curate.py add {out_path} --domain {domain}")
    else:
        if out_path.exists():
            out_path.unlink()
        print(colored("Download failed or file too small (may be a landing page).", Colors.RED))
        print(f"Try manually: {pdf_url}")


def add_to_corpus(pdf_path: str, domain: str):
    """Copy a PDF into corpus/downloads/<domain>/."""
    src = Path(pdf_path)
    if not src.exists():
        print(colored(f"File not found: {src}", Colors.RED))
        return
    if domain not in DOMAINS:
        print(colored(f"Invalid domain '{domain}'. Valid: {', '.join(DOMAINS)}", Colors.RED))
        return

    dest_dir = DOWNLOAD_DIR / domain
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name

    if dest.exists():
        print(colored(f"Already in corpus: {dest}", Colors.CYAN))
        return

    shutil.copy2(src, dest)
    print(colored(f"Added: {dest}", Colors.GREEN))
    print(f"\nNow ingest: create a wiki/papers/<id>.md page for this source.")


def show_coverage(domain: Optional[str] = None):
    """Show PDF count per domain by scanning corpus/downloads/."""
    if domain:
        domains_to_show = [domain] if domain in DOMAINS else []
        if not domains_to_show:
            print(colored(f"Invalid domain '{domain}'.", Colors.RED))
            return
    else:
        domains_to_show = DOMAINS

    print(colored("\n=== Corpus Coverage ===\n", Colors.HEADER))
    total = 0
    for d in domains_to_show:
        d_dir = DOWNLOAD_DIR / d
        pdfs = list(d_dir.glob("*.pdf")) if d_dir.exists() else []
        total += len(pdfs)
        bar = "#" * min(len(pdfs), 40)
        print(f"  {d:<35} {len(pdfs):3}  {bar}")
    print(f"\n  Total: {total} PDFs in corpus/downloads/")


def main():
    parser = argparse.ArgumentParser(description="Knowledge Base Corpus Curation CLI")
    subparsers = parser.add_subparsers(dest="command")

    sp = subparsers.add_parser("search", help="Search OpenAlex for papers")
    sp.add_argument("query")
    sp.add_argument("--domain", help="Domain hint (display only)")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--oa-only", action="store_true")
    sp.add_argument("--abstract", action="store_true")

    fp = subparsers.add_parser("fetch", help="Download OA PDF via Unpaywall")
    fp.add_argument("doi")
    fp.add_argument("--domain", required=True)
    fp.add_argument("--filename")

    ap = subparsers.add_parser("add", help="Add local PDF to corpus")
    ap.add_argument("pdf_path")
    ap.add_argument("--domain", required=True)

    cp = subparsers.add_parser("coverage", help="Show PDF counts per domain")
    cp.add_argument("domain", nargs="?")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return

    if args.command == "search":
        search_papers(args.query, args.domain, args.limit, args.oa_only, args.abstract)
    elif args.command == "fetch":
        fetch_paper(args.doi, args.domain, args.filename)
    elif args.command == "add":
        add_to_corpus(args.pdf_path, args.domain)
    elif args.command == "coverage":
        show_coverage(args.domain)


if __name__ == "__main__":
    main()
