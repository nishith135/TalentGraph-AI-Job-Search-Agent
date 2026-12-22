"""Configured chat-model construction for the agent graph."""

from __future__ import annotations

import os
import re
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama


DEFAULT_OLLAMA_MODEL = "qwen2:7b"
SUPPORTED_PROVIDERS = {"ollama", "google"}
_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")


def get_chat_model(**kwargs: Any) -> BaseChatModel:
    """Build the configured provider model, defaulting to local Ollama."""

    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
        raise ValueError(f"LLM_PROVIDER must be one of: {supported}")

    provider_model_name = "OLLAMA_MODEL" if provider == "ollama" else "GOOGLE_MODEL"
    model = os.getenv(provider_model_name, "").strip()
    if not model:
        model = os.getenv("LLM_MODEL", "").strip()
    if not model:
        model = (DEFAULT_OLLAMA_MODEL if provider == "ollama" else "gemini-2.0-flash")
    if not _MODEL_PATTERN.fullmatch(model):
        raise ValueError("LLM_MODEL must be 1-128 safe model-name characters")

    if provider == "ollama":
        return ChatOllama(model=model, **kwargs)

    if not os.getenv("GOOGLE_API_KEY", "").strip():
        raise ValueError("GOOGLE_API_KEY is required when LLM_PROVIDER=google")
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=model, **kwargs)
