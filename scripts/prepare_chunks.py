#!/usr/bin/env python3
"""
Offline pre-compute: walk a .txt tree, chunk + embed, write JSONL.

Output format (one JSON per line):
  {"chunk_id": "...", "source_uri": "wiki://...", "text": "...", "embedding": [...]}

Separates compute from Neo4j writes so the expensive step is fully reversible.

Embedding settings are read from config.yaml (overridable via env vars).

Usage:
    python3 scripts/prepare_chunks.py \\
        --input build/wiki-chunks \\
        --uri-prefix wiki:// \\
        --uri-suffix .md \\
        --output build/prepared/chunks.jsonl \\
        --workers 4
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_loader as cfg

TARGET_CHARS = 1800
HARD_MAX_CHARS = 2500
MIN_CHARS = 80


def paragraph_chunks(text: str) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paragraphs:
        if len(p) > HARD_MAX_CHARS:
            if buf:
                chunks.append(buf.strip())
                buf = ""
            for i in range(0, len(p), TARGET_CHARS):
                chunks.append(p[i:i + TARGET_CHARS].strip())
            continue
        sep = "\n\n" if buf else ""
        if len(buf) + len(sep) + len(p) > TARGET_CHARS and buf:
            chunks.append(buf.strip())
            buf = p
        else:
            buf = f"{buf}{sep}{p}"
    if buf.strip():
        chunks.append(buf.strip())
    return chunks


def embed(text: str, api_key: str, endpoint: str, model: str, expected_dim: int,
          retries: int = 4) -> list[float]:
    payload = json.dumps({"model": model, "input": [text]}).encode()
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                body = json.loads(resp.read().decode())
                vec = body["data"][0]["embedding"]
                if len(vec) != expected_dim:
                    raise ValueError(f"expected dim {expected_dim}, got {len(vec)}")
                return vec
        except (urllib.error.URLError, urllib.error.HTTPError, KeyError, ValueError) as e:
            last_err = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"embed failed after {retries} retries: {last_err}")


def chunk_id_for(source_uri: str, idx: int) -> str:
    return hashlib.sha256(f"{source_uri}#{idx}".encode()).hexdigest()[:32]


def uri_for(file_path: Path, in_dir: Path, prefix: str, suffix: str) -> str:
    rel = file_path.relative_to(in_dir).with_suffix(suffix)
    return prefix + rel.as_posix()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Directory of .txt files (walked recursively)")
    ap.add_argument("--uri-prefix", required=True, help="e.g. wiki://")
    ap.add_argument("--uri-suffix", default=".md", help="Original extension (default .md)")
    ap.add_argument("--output", required=True, help="JSONL output path")
    ap.add_argument("--workers", type=int, default=4, help="Parallel embedding calls")
    args = ap.parse_args()

    # Settings from config.yaml, overridable by env
    endpoint = os.environ.get("EMBED_ENDPOINT") or cfg.embed_endpoint()
    model = os.environ.get("EMBED_MODEL") or cfg.embed_model()
    expected_dim = int(os.environ.get("EMBED_DIM") or cfg.embed_dim())
    api_key_env = cfg.embed_api_key_env()
    api_key = os.environ.get(api_key_env)
    if not api_key:
        print(f"{api_key_env} not set", file=sys.stderr)
        return 1

    in_dir = Path(args.input)
    files = sorted(in_dir.rglob("*.txt"))
    if not files:
        print(f"no .txt files in {in_dir}", file=sys.stderr)
        return 1

    plan: list[tuple[str, str, str]] = []
    dropped = 0
    for f in files:
        uri = uri_for(f, in_dir, args.uri_prefix, args.uri_suffix)
        pieces = paragraph_chunks(f.read_text(encoding="utf-8"))
        for i, piece in enumerate(pieces):
            if len(piece) < MIN_CHARS:
                dropped += 1
                continue
            plan.append((chunk_id_for(uri, i), uri, piece))

    total = len(plan)
    msg = f"prepared {total} chunks from {len(files)} files"
    if dropped:
        msg += f" (dropped {dropped} <{MIN_CHARS}-char artefacts)"
    print(f"{msg}; embedding with {args.workers} workers...")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_lock = Lock()
    done = 0
    done_lock = Lock()
    started = time.time()

    def worker(item: tuple[str, str, str]) -> tuple[str, str, str, list[float]]:
        cid, uri, text = item
        vec = embed(text, api_key, endpoint, model, expected_dim)
        return cid, uri, text, vec

    with out.open("w", encoding="utf-8") as fp, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(worker, item) for item in plan]
        for fut in as_completed(futures):
            cid, uri, text, vec = fut.result()
            line = json.dumps(
                {"chunk_id": cid, "source_uri": uri, "text": text, "embedding": vec},
                ensure_ascii=False,
            )
            with write_lock:
                fp.write(line + "\n")
            with done_lock:
                done += 1
                if done % 25 == 0 or done == total:
                    rate = done / (time.time() - started)
                    eta = (total - done) / max(rate, 0.01)
                    print(f"  {done}/{total} ({rate:.1f}/s, ETA {eta:.0f}s)")

    elapsed = time.time() - started
    size_mb = out.stat().st_size / 1024 / 1024
    print(f"\nwrote {total} chunks to {out} ({size_mb:.1f} MB) in {elapsed:.0f}s "
          f"(avg {elapsed/total*1000:.0f}ms/chunk)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
