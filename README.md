# knowledge-wiki-template

A reusable scaffold for building LLM-maintained knowledge wikis backed by a Neo4j
knowledge graph and vector search layer.

## What this is

An LLM agent (Claude Code) reads source documents, synthesizes them into structured
wiki pages, compiles those pages into JSON-LD, and ingests them into Neo4j. The graph
drives a vector search API that answers domain questions with synthesized knowledge.

## Quick start

### 1. Configure

```bash
cp config.example.yaml config.yaml
# Edit config.yaml: set project name, domains, Neo4j connection, embedding settings
```

### 2. Scaffold

```bash
python3 scripts/init_project.py
# Creates wiki/domains/<slug>.md stubs, corpus/downloads/<slug>/ dirs,
# graph/domains.jsonld, and graph/context.jsonld with your project prefix.
```

### 3. Ingest sources

```bash
# Find papers
python3 scripts/curate.py search "topic keywords" --oa-only

# Download a paper
python3 scripts/curate.py fetch 10.1234/doi --domain my-domain

# Then: read the PDF, create wiki/papers/<id>.md, wiki/concepts/..., etc.
# See CLAUDE.md for the full ingest workflow.
```

### 4. Compile to graph

```bash
# Regenerate JSON-LD after wiki changes
# (see CLAUDE.md for graph sync commands)

# Open SSH tunnel if Neo4j is remote
ssh -N -L 7687:127.0.0.1:7687 root@<server>

# Push to Neo4j
NEO4J_PASSWORD=<pass> python3 scripts/kg_neo4j.py --input graph/
```

### 5. Build vector index

```bash
for t in concepts protocols frameworks principles examples contraindications; do
  flag=""; [ "$t" = "concepts" ] && flag="--recursive"
  python3 scripts/extract_wiki_to_text.py --input wiki/$t --output build/wiki-chunks/$t $flag
done

SYNTHETIC_API_KEY=<key> python3 scripts/prepare_chunks.py \
  --input build/wiki-chunks --uri-prefix wiki:// --uri-suffix .md \
  --output build/prepared/chunks.jsonl --workers 6

NEO4J_PASSWORD=<pass> python3 scripts/apply_chunks.py \
  --input build/prepared/chunks.jsonl
```

## Repo structure

```
corpus/         # inboard raw sources (PDFs gitignored, dirs tracked)
wiki/           # LLM-maintained markdown -- source of truth
graph/          # compiled JSON-LD for Neo4j
scripts/        # pipeline scripts
config.yaml     # project config (fill this in)
CLAUDE.md       # full schema and workflow reference for the LLM agent
```

## Requirements

- Python 3.10+
- `pip install pyyaml neo4j`
- Neo4j instance (local or remote via SSH tunnel)
- Embedding API key (default: Synthetic / nomic-embed-text)
- `curl` (for paper download)
