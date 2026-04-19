#!/usr/bin/env python3
"""
Apply a pre-computed chunk JSONL to Neo4j.

DESTRUCTIVE: deletes all existing :Chunk, :Document, and orphan entity
nodes in the vector-store layer, then creates the new :Chunk + :Document
graph from JSONL.

Does NOT touch the structured wiki graph (Concept, Protocol, Example,
Framework, Principle, Contraindication from kg_neo4j.py).

Expected env:
  NEO4J_PASSWORD   (bolt://localhost:7687 via SSH tunnel)

Usage (via SSH tunnel):
    NEO4J_PASSWORD=... python3 scripts/apply_chunks.py \\
        --input build/prepared/chunks.jsonl \\
        --batch-size 200
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase

NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")

# Entity labels that exist ONLY as MENTIONS-targets from chunks.
# Listed explicitly to avoid deleting anything from the structured wiki graph
# (Concept, Protocol, Example, Framework, Principle, Contraindication).
ORPHAN_ENTITY_LABELS = [
    "PhysiologicalMechanism", "Person", "PerformanceMetric", "TrainingMethod",
    "Assessment", "Exercise", "TrainingVariable", "Population", "Adaptation",
    "InjuryCondition", "Nutrient", "RecoveryModality", "Equipment",
    "EnvironmentalFactor",
]


def count(session, query: str) -> int:
    return session.run(query).single()[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Prepared chunks JSONL")
    ap.add_argument("--batch-size", type=int, default=200)
    ap.add_argument("--additive", action="store_true",
                    help="Skip the delete phase; only create new chunks. "
                         "Use this when layering tiers on top of an existing corpus.")
    args = ap.parse_args()

    pw = os.environ.get("NEO4J_PASSWORD")
    if not pw:
        print("NEO4J_PASSWORD not set", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"not found: {in_path}", file=sys.stderr)
        return 1

    rows: list[dict] = []
    with in_path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if not rows:
        print("no rows in input", file=sys.stderr)
        return 1
    print(f"loaded {len(rows)} prepared chunks")

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, pw))

    with driver.session() as s:
        # ---- BEFORE SNAPSHOT ----
        before_chunks = count(s, "MATCH (c:Chunk) RETURN count(c)")
        before_docs   = count(s, "MATCH (d:Document) RETURN count(d)")
        before_concepts = count(s, "MATCH (c:Concept) RETURN count(c)")
        before_protocols = count(s, "MATCH (p:Protocol) RETURN count(p)")
        print(f"\nBEFORE:")
        print(f"  :Chunk      = {before_chunks}")
        print(f"  :Document   = {before_docs}")
        print(f"  :Concept    = {before_concepts}  (structured — must stay unchanged)")
        print(f"  :Protocol   = {before_protocols}  (structured — must stay unchanged)")

        if not args.additive:
            # ---- DELETE OLD CHUNKS + documents + orphan entities ----
            # Chunks are deleted in batches to keep transactions bounded.
            print(f"\n[1/4] deleting old :Chunk nodes...")
            t0 = time.time()
            deleted_chunks = 0
            while True:
                rec = s.run(
                    """
                    MATCH (c:Chunk)
                    WITH c LIMIT $n
                    DETACH DELETE c
                    RETURN count(c) AS n
                    """,
                    n=args.batch_size,
                ).single()
                d = rec["n"] if rec else 0
                deleted_chunks += d
                if d == 0:
                    break
            print(f"  deleted {deleted_chunks} chunks in {time.time()-t0:.1f}s")

            print(f"[2/4] deleting old :Document nodes...")
            t0 = time.time()
            deleted_docs = s.run(
                "MATCH (d:Document) DETACH DELETE d RETURN count(d) AS n"
            ).single()["n"]
            print(f"  deleted {deleted_docs} documents in {time.time()-t0:.1f}s")

            print(f"[3/4] deleting orphan entity nodes...")
            t0 = time.time()
            total_orphans = 0
            for lbl in ORPHAN_ENTITY_LABELS:
                rec = s.run(
                    f"MATCH (n:{lbl}) WHERE NOT (n)--() DETACH DELETE n RETURN count(n) AS n"
                ).single()
                k = rec["n"] if rec else 0
                total_orphans += k
                if k:
                    print(f"    {lbl}: -{k}")
            print(f"  deleted {total_orphans} orphan entities in {time.time()-t0:.1f}s")
        else:
            print(f"\n[additive mode] skipping delete phase")

        # ---- CREATE NEW CHUNKS (batched, idempotent via MERGE) ----
        step = "appending" if args.additive else "creating"
        print(f"[4/4] {step} {len(rows)} :Chunk nodes + :Document nodes...")
        t0 = time.time()
        created = 0
        for i in range(0, len(rows), args.batch_size):
            batch = rows[i:i + args.batch_size]
            s.run(
                """
                UNWIND $rows AS row
                MERGE (d:Document {uri: row.source_uri})
                MERGE (c:Chunk {chunk_id: row.chunk_id})
                  ON CREATE SET c.text = row.text,
                                c.source_uri = row.source_uri,
                                c.embedding = row.embedding
                  ON MATCH  SET c.text = row.text,
                                c.source_uri = row.source_uri,
                                c.embedding = row.embedding
                MERGE (c)-[:FROM_DOCUMENT]->(d)
                """,
                rows=batch,
            )
            created += len(batch)
            if created % (args.batch_size * 2) == 0 or created == len(rows):
                rate = created / (time.time() - t0)
                print(f"  {created}/{len(rows)} ({rate:.0f}/s)")
        print(f"  wrote {created} chunks in {time.time()-t0:.1f}s")

        # ---- AFTER SNAPSHOT + VERIFY ----
        after_chunks = count(s, "MATCH (c:Chunk) RETURN count(c)")
        after_docs   = count(s, "MATCH (d:Document) RETURN count(d)")
        after_concepts = count(s, "MATCH (c:Concept) RETURN count(c)")
        after_protocols = count(s, "MATCH (p:Protocol) RETURN count(p)")

        if args.additive:
            expected_chunks = before_chunks + len(rows)
            expected_docs   = before_docs + len({r["source_uri"] for r in rows})
        else:
            expected_chunks = len(rows)
            expected_docs   = len({r["source_uri"] for r in rows})

        print(f"\nAFTER:")
        print(f"  :Chunk      = {after_chunks}   (expected {expected_chunks})")
        print(f"  :Document   = {after_docs}   (expected ~{expected_docs})")
        print(f"  :Concept    = {after_concepts}   (should match before={before_concepts})")
        print(f"  :Protocol   = {after_protocols}   (should match before={before_protocols})")

        ok = (
            after_chunks == expected_chunks
            and after_concepts == before_concepts
            and after_protocols == before_protocols
        )
        print(f"\nresult: {'OK' if ok else 'MISMATCH - INVESTIGATE'}")

    driver.close()
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
