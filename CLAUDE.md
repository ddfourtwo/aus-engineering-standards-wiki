# Knowledge Wiki -- LLM Knowledge Base Schema

A structured knowledge base for a well-defined domain, maintained by an LLM agent.
The wiki compiles to a Neo4j knowledge graph delivered to end users via a query API.

---

## Architecture

Three layers:

1. **Corpus** (`corpus/`) -- Raw sources: PDFs, epubs, research notes. Inboard. Gitignored by extension (PDFs/epubs don't get committed, but directory structure and .gitkeep files do). Never modify source files.
2. **Wiki** (`wiki/`) -- LLM-maintained markdown. Source of truth for all knowledge.
3. **Graph** (`graph/`) -- Compiled JSON-LD output generated FROM the wiki. Neo4j runtime.

The agent reads corpus sources and updates the wiki. The wiki compiles to JSON-LD. JSON-LD gets ingested into Neo4j via `scripts/kg_neo4j.py`. The Neo4j graph delivers actionable knowledge to end users -- not raw text, synthesized understanding.

### Corpus references

Wiki paper pages use `file_path: corpus://downloads/...` to record provenance. The `corpus://` prefix indicates the file lives in `corpus/` within this repo. When reading a source, resolve `corpus://` to `./corpus/`.

---

## Setup

1. Copy `config.example.yaml` to `config.yaml` and fill in:
   - `project.name`, `project.slug`, `project.node_prefix`, `project.vocab_url`
   - `domains` list
   - `neo4j` connection settings
   - `curate.polite_email` -- **ALWAYS use a fake email** (e.g. `anonymous@example.com`). OpenAlex and Unpaywall only use this as a courtesy identifier; never put a real address here as it ends up in logs and git history.
2. Run `python3 scripts/init_project.py` to scaffold wiki/domains/, graph/domains.jsonld, etc.

---

## Wiki Structure

```
wiki/
  index.md              # content catalog (updated on every ingest)
  log.md                # append-only history (ingests, queries, lints)
  domains/              # one page per domain
  concepts/             # one page per concept, subdirs by domain
  frameworks/           # named frameworks
  principles/           # domain principles
  papers/               # one page per source document
  researchers/          # key researchers
  protocols/            # actionable step-by-step protocols
  examples/             # worked plans, case studies, decision scenarios
  contraindications/    # safety and risk pages
```

Examples are synthesised from protocols and concepts -- they have no raw source to migrate from. Create them during ingest (when a protocol is rich enough to demonstrate), on query (when a user asks for a concrete plan), or in a dedicated synthesis pass.

---

## Page Types and Frontmatter

All pages use YAML frontmatter. Fields marked `*` are required.

### Domain page

```yaml
---
type: domain          # *
id: <slug>            # * slug
title: <Title>        # *
summary: |            # * one paragraph
  ...
concepts: []          # links to concept slugs in this domain
frameworks: []
principles: []
key_papers: []        # top 5-10 paper slugs
key_researchers: []
gaps: []              # known knowledge gaps
updated: YYYY-MM-DD   # *
---
```

Sections: Summary, Key Concepts, Frameworks, Principles, Protocols, Key Papers, Researchers, Open Questions / Gaps

### Concept page

```yaml
---
type: concept         # *
id: <domain>/<slug>   # * domain/slug
title: <Title>        # *
domain: <domain>      # *
synonyms: []
evidence_level: narrative-review  # * see evidence levels below
status: established   # established | contested | emerging | deprecated
summary: |
  ...
key_papers: []
related_concepts: []
protocols: []
contradictions: []
updated: YYYY-MM-DD
---
```

Sections: Definition, Mechanisms, Evidence, Protocols, Related Concepts, Debates / Contradictions

### Framework page

```yaml
---
type: framework
id: <slug>
title: <Title>
domain: [<domain>]
evidence_level: narrative-review
status: established
summary: |
  ...
components: []
key_papers: []
limitations: []
protocols: []
updated: YYYY-MM-DD
---
```

### Principle page

```yaml
---
type: principle
id: <slug>
title: <Title>
domain: [<domain>]
evidence_level: established-consensus
summary: |
  ...
applies_to: []
key_papers: []
updated: YYYY-MM-DD
---
```

### Paper page

```yaml
---
type: paper
id: <author>-<year>-<slug>   # * e.g. smith-2022-fatigue-mechanisms
title: "..."                  # *
authors: [...]                # *
year: 2022                    # *
journal: ...
doi: ...
tier: 1                       # 1=meta-analysis/RCT, 2=review, 3=applied/textbook
domains: [<domain>]
evidence_level: narrative-review
concepts_established: []
concepts_supported: []
contradicts: []
acquisition_status: acquired  # acquired | pending | unavailable
file_path: corpus://downloads/<domain>/<filename>.pdf
updated: YYYY-MM-DD
---
```

Sections: Key Findings, Methods, Practical Implications, Limitations, Related Papers

### Researcher page

```yaml
---
type: researcher
id: <firstname>-<lastname>
title: <Full Name>
affiliation: ...
primary_domains: [<domain>]
summary: |
  ...
key_contributions: []
updated: YYYY-MM-DD
---
```

### Protocol page

```yaml
---
type: protocol
id: <slug>
title: <Title>
domain: <domain>
evidence_level: practitioner-framework
source: <paper-or-source-slug>
three_questions:
  what_is_it: |
  how_to_do_it: |
  how_to_adjust: |
equipment_required: []
field_applicable: true
updated: YYYY-MM-DD
---
```

Sections: Overview, Protocol Steps, Autoregulation, Equipment, Evidence Base, Contraindications, Related Protocols

### Example page

```yaml
---
type: example
id: <descriptive-slug>        # *
title: "..."                   # *
domain: [<domain>]             # *
subject_profile: |             # * who this is for
  ...
scenario: |                    # * what situation this addresses
  ...
protocols: []
concepts: []
duration: ...
difficulty: intermediate       # beginner | intermediate | advanced | expert
equipment_required: []
key_decision_points: []
expected_outcomes: []
updated: YYYY-MM-DD
---
```

Sections: Subject Profile, Scenario, The Plan, Key Decision Points, Expected Outcomes, Worked Variations

### Contraindication page

```yaml
---
type: contraindication
id: <slug>
title: <Title>
risk_level: high    # high | moderate | low
domains: [<domain>]
condition: |
intervention: |
effect: |
recommendation: |
key_papers: []
updated: YYYY-MM-DD
---
```

---

## Evidence Levels

| Value | Meaning |
|-------|---------|
| `systematic-review-meta-analysis` | Tier 1: pooled evidence |
| `rct` | Tier 1: randomised controlled trial |
| `prospective-cohort` | Tier 2: observational |
| `narrative-review` | Tier 2: expert synthesis |
| `theoretical-model` | Tier 2: derived framework |
| `case-study` | Tier 3: single subject |
| `practitioner-framework` | Tier 3: applied framework |
| `established-consensus` | Cross-tier: agreed across multiple sources |
| `contested` | Active debate in literature |
| `emerging` | Preliminary evidence only |

---

## The Three Questions

Every protocol page must answer all three. Concept pages answer the first. Papers back answers with evidence.

| Question | Answered by |
|----------|------------|
| What is it? | concept pages, paper pages |
| How do I do it? | protocol pages (`how_to_do_it`) |
| How do I adjust? | protocol pages (`how_to_adjust`), autoregulation concepts |

A knowledge gap exists when a concept has no linked protocol (can explain but not prescribe), or a protocol has no `how_to_adjust` section (can prescribe but not autoregulate).

---

## Workflows

### Ingest a new source

1. Read the source document
2. Discuss key takeaways; identify which of the Three Questions it answers
3. Create or update `wiki/papers/<id>.md`
4. For each concept/framework/principle the source establishes or revises:
   - Create the page if it doesn't exist
   - Update `summary`, `status`, `evidence_level`, `key_papers`
   - Note any contradictions with existing pages
5. Update the relevant `wiki/domains/<domain>.md`
6. Create or update `wiki/protocols/<id>.md` if the source contains an actionable protocol
7. Update `wiki/researchers/<id>.md` for any new key researchers
8. Append entry to `wiki/log.md`
9. Update `wiki/index.md`
10. Run graph sync (see below)

### Ingest a raw PDF

Same as above, but first: read the PDF, extract key findings, write a paper page with `acquisition_status: acquired` and `file_path: corpus://downloads/<domain>/<file>.pdf`.

### Query

1. Read `wiki/index.md` to find relevant pages
2. Read the pages
3. Synthesise an answer citing wiki pages (not raw sources)
4. If the answer is non-trivial and reusable, file it as a new wiki page
5. Append a `## [YYYY-MM-DD] query | <question>` entry to `wiki/log.md`

### Lint

Check for and fix:
- Concepts with no linked protocols (Three Questions gap)
- Protocols with no `how_to_adjust` section
- Orphan pages (no inbound links from any other wiki page)
- Concepts mentioned in body text but lacking their own page
- `contradictions` fields that are undocumented (flag, don't guess resolution)

Append a `## [YYYY-MM-DD] lint` entry to `wiki/log.md` with findings.

### Hard Rule: What Goes in the Graph

**Papers, researchers, book titles, authors, ISBNs, and bibliographic sources NEVER go into the graph.** They belong in the wiki only.

The graph contains only synthesised, actionable knowledge:
- Concepts, Frameworks, Principles, Protocols, Examples, Contraindications

Provenance lives in wiki frontmatter (`key_papers`, `source`). It does not replicate into JSON-LD or Neo4j.

---

## Graph sync

After any wiki change, regenerate the corresponding JSON-LD in `graph/`:

**Only these page types compile to JSON-LD:** concept, framework, principle, protocol, example, contraindication. Papers and researchers are wiki-only.

| Wiki field | JSON-LD field |
|-----------|--------------|
| `id` | `@id` as `<node_prefix><type>/<id>` |
| `type` | `@type` (capitalized) |
| `title` | `title` |
| `summary` | `description` |
| `domain` | `domains` as `<node_prefix>domain/<slug>` |
| `evidence_level` | `evidenceLevel` as `<node_prefix>evidence/<slug>` |

After generating JSON-LD, push to Neo4j:

```bash
# Open SSH tunnel (if Neo4j is on a remote server)
ssh -N -L 7687:127.0.0.1:7687 <ssh_host> &

# Run ingestion (MERGE -- idempotent, safe to re-run)
NEO4J_PASSWORD=<pass> python3 scripts/kg_neo4j.py --input graph/

# Close tunnel
kill %1
```

**IMPORTANT: Every wiki change that affects graph-eligible pages requires BOTH:**
1. Regenerate the JSON-LD file in `graph/`
2. Re-run `kg_neo4j.py` to push to Neo4j

---

## Vector chunk sync

The wiki also feeds a vector-search layer (`:Chunk` nodes with embeddings).

**Pipeline:**

```bash
# 1. Extract graph-eligible wiki pages to flat text
for t in concepts protocols frameworks principles examples contraindications; do
  flag=""; [ "$t" = "concepts" ] && flag="--recursive"
  python3 scripts/extract_wiki_to_text.py \
    --input "wiki/$t" --output "build/wiki-chunks/$t" $flag
done

# 2. Pre-compute chunks + embeddings (reversible, no Neo4j writes)
SYNTHETIC_API_KEY=<key> python3 scripts/prepare_chunks.py \
  --input build/wiki-chunks --uri-prefix wiki:// --uri-suffix .md \
  --output build/prepared/chunks.jsonl --workers 6

# 3. Back up current :Chunk nodes
NEO4J_PASSWORD=<pass> python3 scripts/backup_chunks.py \
  --output "build/backup/chunks-$(date +%Y%m%d-%H%M%S).jsonl"

# 4. Atomic swap: delete old chunks + insert new
NEO4J_PASSWORD=<pass> python3 scripts/apply_chunks.py \
  --input build/prepared/chunks.jsonl
```

**Key properties:**
- URI scheme `wiki://<type>/[<domain>/]<slug>.md`
- Chunk IDs: deterministic `sha256(source_uri + '#' + idx)[:32]` -- idempotent
- `apply_chunks.py` verifies structured graph nodes (Concept, Protocol) stay unchanged
- Hard rule: papers and researchers do NOT get chunked

**When to re-run:**
- After any substantive wiki content change to a graph-eligible page
- After adding new wiki pages in the 6 eligible types

### Additive tiers (`--additive`)

Layer additional source tiers (e.g. textbooks, practitioner guides) without destroying the primary `wiki://` tier:

```bash
SYNTHETIC_API_KEY=<key> python3 scripts/prepare_chunks.py \
  --input build/textbook-chunks --uri-prefix corpus://textbooks/ --uri-suffix .txt \
  --output build/textbook-prepared/chunks.jsonl --workers 8

NEO4J_PASSWORD=<pass> python3 scripts/apply_chunks.py \
  --input build/textbook-prepared/chunks.jsonl --additive
```

**Rollback a single tier:**

```cypher
MATCH (c:Chunk) WHERE c.source_uri STARTS WITH 'corpus://textbooks/'
DETACH DELETE c;
```

---

## Naming Conventions

- Page IDs: lowercase, hyphen-separated. No underscores.
- Paper IDs: `<first-author-lastname>-<year>-<slug>`
- Concept IDs: `<domain>/<concept-slug>`
- File paths: match the ID.
- Cross-links: standard markdown relative paths.

---

## index.md Format

```markdown
# Wiki Index

_Last updated: YYYY-MM-DD -- N pages_

## Domains
| Page | Summary | Updated |

## Concepts
| Page | Domain | Evidence | Updated |

## Frameworks / Principles / Protocols / Examples / Contraindications
...

## Papers
| Page | Authors | Year | Tier | Updated |

## Researchers
...
```

---

## log.md Format

```markdown
## [YYYY-MM-DD] ingest | Source Title
- Pages created: ...
- Pages updated: ...
- Contradictions flagged: ...

## [YYYY-MM-DD] query | Question asked
- Pages consulted: ...
- Result filed as: ...

## [YYYY-MM-DD] lint
- Gaps found: ...
- Fixed: ...
- Flagged for review: ...
```

---

## Research Tooling

`scripts/curate.py` provides paper discovery and download.

```bash
# Find papers (OpenAlex, free, no API key)
python3 scripts/curate.py search "topic keywords" --oa-only --limit 20

# Download OA PDF (Unpaywall, free, no API key)
python3 scripts/curate.py fetch 10.1007/s40279-020-01378-6 --domain <domain>
python3 scripts/curate.py fetch 10.1007/s40279-020-01378-6 --domain <domain> --filename smith-2020-topic

# Add a local PDF to corpus
python3 scripts/curate.py add /path/to/paper.pdf --domain <domain>

# Check how many PDFs are in each domain
python3 scripts/curate.py coverage
```

---

## Key Constants

| Item | Value |
|------|-------|
| Node prefix | set in `config.yaml` as `project.node_prefix` |
| Domains | set in `config.yaml` as `domains` list |
| Neo4j server | set in `config.yaml` as `neo4j.ssh_host` |
| Neo4j bolt | `bolt://127.0.0.1:7687` (localhost only -- SSH tunnel required for remote) |
| Neo4j user | set in `config.yaml` as `neo4j.user` |
| Neo4j password | `NEO4J_PASSWORD` env var |
| Structured graph ingestion | `scripts/kg_neo4j.py --input graph/` |
| Vector chunk ingestion | extract + `scripts/prepare_chunks.py` + `scripts/apply_chunks.py` |
| Embedding model | set in `config.yaml` as `embedding.model` |
| Embedding credential | env var named by `config.yaml` `embedding.api_key_env` |
| Chunk URI scheme | `wiki://<type>/[<domain>/]<slug>.md` |
