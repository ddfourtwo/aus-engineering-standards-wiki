#!/usr/bin/env python3
"""
Dump all :Chunk nodes from Neo4j to JSONL for rollback.

Captures chunk_id, source_uri, text, and the linked Document uri.
Does NOT capture embeddings (they can be regenerated from text).

Usage (with SSH tunnel to kb-neo4j open on 7687):
    NEO4J_PASSWORD=<pass> python3 scripts/backup_chunks.py \\
        --output build/backup/chunks-$(date +%Y%m%d-%H%M%S).jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from neo4j import GraphDatabase

NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True, help="Output JSONL file")
    args = ap.parse_args()

    pw = os.environ.get("NEO4J_PASSWORD")
    if not pw:
        print("NEO4J_PASSWORD not set", file=sys.stderr)
        return 1

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, pw))
    count = 0
    with driver.session() as s, out.open("w", encoding="utf-8") as f:
        result = s.run(
            """
            MATCH (c:Chunk)
            OPTIONAL MATCH (c)-[:FROM_DOCUMENT]->(d:Document)
            RETURN c.chunk_id AS chunk_id,
                   c.source_uri AS source_uri,
                   c.text AS text,
                   d.uri AS document_uri
            """
        )
        for r in result:
            f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            count += 1
    driver.close()

    size_mb = out.stat().st_size / 1024 / 1024
    print(f"wrote {count} chunks to {out} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
