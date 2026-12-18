"""Lazy, consistently configured access to the sentence-transformer model."""

from functools import lru_cache
import os
from pathlib import Path

from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
_CACHE_DIR_NAME = "models--sentence-transformers--all-MiniLM-L6-v2"


def _local_model_cache_available() -> bool:
    """Return whether a usable Hugging Face snapshot is present locally."""
    cache_roots = [
        os.environ.get("HF_HUB_CACHE"),
        os.environ.get("TRANSFORMERS_CACHE"),
        os.path.join(os.environ.get("HF_HOME", ""), "hub")
        if os.environ.get("HF_HOME")
        else None,
        os.path.join(Path.home(), ".cache", "huggingface", "hub"),
    ]

    for root in cache_roots:
        if not root:
            continue
        model_cache = Path(root) / _CACHE_DIR_NAME
        snapshots = model_cache / "snapshots"
        if any(snapshot.is_dir() for snapshot in snapshots.glob("*")):
            return True
    return False


def _local_files_only() -> bool:
    """Use local-only loading when explicitly requested or locally available."""
    configured = os.getenv("TALENTGRAPH_HF_LOCAL_ONLY", "").lower()
    if configured in {"1", "true", "yes", "on"}:
        return True

    offline = os.getenv("HF_HUB_OFFLINE", "").lower()
    transformers_offline = os.getenv("TRANSFORMERS_OFFLINE", "").lower()
    if offline in {"1", "true", "yes", "on"} or transformers_offline in {
        "1",
        "true",
        "yes",
        "on",
    }:
        return True

    return _local_model_cache_available()


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """Load the embedding model once, only when an embedding is requested."""
    return SentenceTransformer(
        MODEL_NAME,
        local_files_only=_local_files_only(),
    )
