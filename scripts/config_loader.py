"""
Shared config loader for all scripts. Reads config.yaml from the project root.

Project root is detected as the directory containing config.yaml, walking up
from this script's location.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    print("PyYAML required: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

_config: dict[str, Any] | None = None


def _find_project_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / "config.yaml").exists():
            return parent
    raise FileNotFoundError(
        f"config.yaml not found in {start} or any parent directory. "
        "Run scripts from the project root or copy config.example.yaml to config.yaml."
    )


def load() -> dict[str, Any]:
    global _config
    if _config is not None:
        return _config
    root = _find_project_root(Path(__file__).resolve().parent)
    with (root / "config.yaml").open() as f:
        _config = yaml.safe_load(f) or {}
    _config["_project_root"] = root
    return _config


def project_root() -> Path:
    return load()["_project_root"]


def node_prefix() -> str:
    return load().get("project", {}).get("node_prefix", "kg:")


def domains() -> list[str]:
    return load().get("domains", [])


def neo4j_uri() -> str:
    return load().get("neo4j", {}).get("uri", "bolt://127.0.0.1:7687")


def neo4j_user() -> str:
    return load().get("neo4j", {}).get("user", "neo4j")


def embed_endpoint() -> str:
    return load().get("embedding", {}).get(
        "endpoint", "https://api.synthetic.new/openai/v1/embeddings"
    )


def embed_model() -> str:
    return load().get("embedding", {}).get("model", "hf:nomic-ai/nomic-embed-text-v1.5")


def embed_dim() -> int:
    return load().get("embedding", {}).get("dim", 768)


def embed_api_key_env() -> str:
    return load().get("embedding", {}).get("api_key_env", "SYNTHETIC_API_KEY")


def corpus_path() -> Path:
    rel = load().get("corpus", {}).get("path", "./corpus")
    return (project_root() / rel).resolve()


def polite_email() -> str:
    return load().get("curate", {}).get("polite_email", "anonymous@example.com")
