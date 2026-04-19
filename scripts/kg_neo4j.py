#!/usr/bin/env python3
"""
Neo4j ingestion script -- reads all JSON-LD from graph/ and MERGEs into Neo4j.

Usage (with SSH tunnel already open on port 7687):
    NEO4J_PASSWORD=<pass> python3 scripts/kg_neo4j.py --input graph/

Connection settings are read from config.yaml; override with env vars:
    NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_loader as cfg

from neo4j import GraphDatabase

NEO4J_URI = os.environ.get("NEO4J_URI") or cfg.neo4j_uri()
NEO4J_USER = os.environ.get("NEO4J_USER") or cfg.neo4j_user()
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "")

TYPE_LABEL = {
    "Concept": "Concept",
    "Framework": "Framework",
    "TrainingPrinciple": "Principle",
    "Protocol": "Protocol",
    "Example": "Example",
    "Contraindication": "Contraindication",
}

SKIP_FIELDS = {"@context", "@id", "@type", "domains", "evidenceLevel",
               "components", "appliesTo", "supportingPapers", "relatedProtocols"}


def load_jsonld(path: Path):
    try:
        data = json.loads(path.read_text())
        if "@id" not in data or "@type" not in data:
            return None
        return data
    except Exception as e:
        print(f"  skip {path.name}: {e}")
        return None


def strip_prefix(raw: str, prefix: str) -> str:
    return raw.replace(prefix, "")


def upsert_node(tx, label: str, node_id_val: str, props: dict):
    props["id"] = node_id_val
    query = (
        f"MERGE (n:{label} {{id: $id}}) "
        "SET n += $props "
        "RETURN n.id"
    )
    tx.run(query, id=node_id_val, props=props)


def upsert_edge(tx, src_id: str, rel: str, tgt_id: str):
    query = (
        "MATCH (a {id: $src}), (b {id: $tgt}) "
        f"MERGE (a)-[:{rel}]->(b)"
    )
    tx.run(query, src=src_id, tgt=tgt_id)


def extract_props(data: dict) -> dict:
    props = {}
    for k, v in data.items():
        if k in SKIP_FIELDS:
            continue
        if isinstance(v, list):
            props[k] = [str(i) for i in v]
        elif isinstance(v, (str, int, float, bool)):
            props[k] = v
    return props


def ingest(graph_dir: Path, driver, prefix: str):
    stats = {"nodes": 0, "edges": 0, "skipped": 0}

    files = [
        f for f in graph_dir.rglob("*.jsonld")
        if f.name not in ("context.jsonld", "domains.jsonld", "evidence-levels.jsonld")
        and "edges" not in f.parts
    ]
    edge_files = list((graph_dir / "edges").glob("*.jsonld"))

    print(f"Found {len(files)} node files, {len(edge_files)} edge files")

    with driver.session() as session:
        for f in sorted(files):
            data = load_jsonld(f)
            if not data:
                stats["skipped"] += 1
                continue

            raw_type = data.get("@type", "")
            label = TYPE_LABEL.get(raw_type)
            if not label:
                # Try stripping prefix from type
                stripped_type = raw_type.replace(prefix, "")
                label = TYPE_LABEL.get(stripped_type)
            if not label:
                print(f"  skip {f.name}: unknown type '{raw_type}'")
                stats["skipped"] += 1
                continue

            nid = strip_prefix(data["@id"], prefix)
            props = extract_props(data)

            for k in ("domains", "evidenceLevel"):
                val = data.get(k)
                if isinstance(val, list):
                    props[k] = [strip_prefix(v, prefix) for v in val]
                elif isinstance(val, str):
                    props[k] = strip_prefix(val, prefix)

            session.execute_write(upsert_node, label, nid, props)
            stats["nodes"] += 1

        print(f"  {stats['nodes']} nodes written")

        for ef in edge_files:
            try:
                raw = json.loads(ef.read_text())
                if isinstance(raw, dict) and "@graph" in raw:
                    edges = raw["@graph"]
                elif isinstance(raw, list):
                    edges = raw
                else:
                    edges = [raw]
                for edge in edges:
                    src = strip_prefix(edge.get("source", edge.get("subject", "")), prefix)
                    tgt = strip_prefix(edge.get("target", edge.get("object", "")), prefix)
                    rel = edge.get("@type", edge.get("relation", edge.get("type", "RELATED_TO")))
                    rel = rel.upper().replace("-", "_").replace(":", "_")
                    if src and tgt and not src.startswith("paper/"):
                        session.execute_write(upsert_edge, src, rel, tgt)
                        stats["edges"] += 1
            except Exception as e:
                print(f"  edge file {ef.name}: {e}")

        print(f"  {stats['edges']} edges written")
        print(f"  {stats['skipped']} files skipped")

    return stats


def main():
    parser = argparse.ArgumentParser(description="Ingest graph/ JSON-LD into Neo4j")
    parser.add_argument("--input", required=True, help="Path to graph/ directory")
    args = parser.parse_args()

    if not NEO4J_PASSWORD:
        print("NEO4J_PASSWORD environment variable not set")
        sys.exit(1)

    graph_dir = Path(args.input).resolve()
    if not graph_dir.exists():
        print(f"Error: {graph_dir} does not exist")
        sys.exit(1)

    prefix = cfg.node_prefix()
    print(f"Connecting to {NEO4J_URI} as {NEO4J_USER} (node prefix: {prefix})...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        driver.verify_connectivity()
        print("Connected.\n")
    except Exception as e:
        print(f"Connection failed: {e}")
        sys.exit(1)

    stats = ingest(graph_dir, driver, prefix)
    driver.close()

    print(f"\nDone: {stats['nodes']} nodes, {stats['edges']} edges, {stats['skipped']} skipped")


if __name__ == "__main__":
    main()
