"""Offline tests for configured and injected chat models."""

import pytest

from agents import intake_agent as intake_module
from agents.model import get_chat_model


def test_default_model_is_local_ollama(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")
    monkeypatch.setattr("agents.model.ChatOllama", lambda **kwargs: kwargs)

    assert get_chat_model(temperature=0.0) == {"model": "llama3.1:8b", "temperature": 0.0}


def test_provider_specific_model_wins_over_generic_model(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "qwen2:7b")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setattr("agents.model.ChatOllama", lambda **kwargs: kwargs)
    assert get_chat_model() == {"model": "llama3.1:8b"}

    monkeypatch.setenv("LLM_PROVIDER", "google")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("GOOGLE_MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(
        "langchain_google_genai.ChatGoogleGenerativeAI",
        lambda **kwargs: kwargs,
    )
    assert get_chat_model() == {"model": "gemini-2.5-flash"}


def test_provider_and_model_are_validated(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "not-a-provider")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        get_chat_model()

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("LLM_MODEL", "bad model name")
    with pytest.raises(ValueError, match="LLM_MODEL"):
        get_chat_model()


def test_intake_accepts_an_injected_model(monkeypatch):
    injected = object()
    seen = {}

    class FakeChain:
        def invoke(self, _payload):
            return type("Response", (), {"content": '{"seniority": null, "location": null, "required_skills": []}'})()

    class FakePrompt:
        def __or__(self, model):
            seen["model"] = model
            return FakeChain()

    monkeypatch.setattr(intake_module, "INTAKE_PROMPT", FakePrompt())
    result = intake_module.intake_agent(
        {"user_query": "show me jobs", "trace_id": None},
        model=injected,
    )

    assert seen["model"] is injected
    assert result["original_filters"]["required_skills"] == []
