"""Offline graph construction checks.

The production graph imports modules that initialize model/database clients.
These tests replace those external boundaries before importing the graph so
collection and compilation never require Supabase, Hugging Face, or a model.
"""

from __future__ import annotations

import importlib
import sys
import types
from typing import Any


def test_graph_import_and_compile_without_external_services(monkeypatch: Any) -> None:
    """The six-node graph can compile without contacting external services."""

    calls = {"model_init": 0, "encode": 0, "rpc": 0}

    class FakeSentenceTransformer:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            calls["model_init"] += 1

        def encode(self, *_args: Any, **_kwargs: Any) -> list[float]:
            calls["encode"] += 1
            return [0.0]

    class FakeSupabase:
        def rpc(self, *_args: Any, **_kwargs: Any) -> Any:
            calls["rpc"] += 1
            raise AssertionError("graph compilation must not call Supabase")

    fake_embeddings = types.ModuleType("sentence_transformers")
    fake_embeddings.SentenceTransformer = FakeSentenceTransformer
    fake_database = types.ModuleType("ingestion.database")
    fake_database.supabase = FakeSupabase()

    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_embeddings)
    monkeypatch.setitem(sys.modules, "ingestion.database", fake_database)
    for module_name in (
        "agents.graph",
        "agents.retrieval_agent",
        "agents.analysis_agent",
        "retrieval.gap_analysis",
    ):
        sys.modules.pop(module_name, None)

    graph_module = importlib.import_module("agents.graph")
    compiled = graph_module.build_graph()
    node_names = set(compiled.get_graph().nodes)

    assert {"intake", "retrieval", "analysis", "critique", "tailoring", "response"} <= node_names
    assert calls["model_init"] == 0
    assert calls["encode"] == 0
    assert calls["rpc"] == 0
