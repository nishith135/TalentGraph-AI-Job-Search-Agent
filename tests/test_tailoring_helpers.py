"""Offline tests for tailoring response parsing and sanitization."""

from agents import tailoring_agent as tailoring_module
from agents.tailoring_agent import _parse_tailoring_response, _sanitize_text


def test_parse_tailoring_response_normalizes_malformed_fields() -> None:
    parsed = _parse_tailoring_response(
        '[{"job_title": "Backend Engineer", "tailored_bullets": ["Built APIs", 7], '
        '"skill_gaps": "django"}]'
    )

    assert len(parsed) == 1
    assert parsed[0].job_title == "Backend Engineer"
    assert parsed[0].tailored_bullets == ["Built APIs"]
    assert parsed[0].skill_gaps == []


def test_parse_tailoring_response_preserves_malformed_entry_position() -> None:
    parsed = _parse_tailoring_response('[{"job_title": "First"}, "malformed", {"company": "Acme"}]')

    assert [item.job_title for item in parsed] == ["First", "", ""]
    assert [item.company for item in parsed] == ["", "", "Acme"]


def test_sanitize_text_matches_punctuated_skill_names_case_insensitively() -> None:
    text = "Python is supported. Experience with Node.js is required. Django is preferred."

    assert _sanitize_text(text, ["node.js"]) == "Python is supported. Django is preferred."


def test_tailoring_propagates_retrieved_job_identity(monkeypatch) -> None:
    class FakeChain:
        def invoke(self, _payload):
            return type("Response", (), {"content": '[{"job_title":"Backend Engineer","company":"Acme","tailored_summary":"Python engineer.","tailored_bullets":["Built APIs."],"skill_gaps":[]}]'})()

    class FakePrompt:
        def __or__(self, _llm):
            return FakeChain()

    monkeypatch.setattr(tailoring_module, "TAILORING_PROMPT", FakePrompt())
    monkeypatch.setattr(tailoring_module, "get_chat_model", lambda **_kwargs: object())
    monkeypatch.setattr(tailoring_module, "_load_resume_text_safe", lambda _path: "")

    result = tailoring_module.tailoring_agent({
        "retrieved_jobs": [{
            "id": 42,
            "title": "Backend Engineer",
            "company": "Acme",
            "description": "Build APIs",
            "extracted_skills": ["Python"],
        }],
        "gap_analysis": {
            "resume_skills": ["Python"],
            "per_job": [{"skills_matched": ["Python"], "skills_missing": []}],
        },
        "resume_path": "resume.pdf",
        "trace_id": None,
    })

    assert result["tailored_resumes"][0]["job_id"] == "42"


def test_tailoring_only_passes_ollama_options_to_model_factory(monkeypatch) -> None:
    class FakeChain:
        def invoke(self, _payload):
            return type("Response", (), {"content": "[]"})()

    class FakePrompt:
        def __or__(self, _llm):
            return FakeChain()

    seen = []
    monkeypatch.setattr(tailoring_module, "TAILORING_PROMPT", FakePrompt())
    monkeypatch.setattr(tailoring_module, "_load_resume_text_safe", lambda _path: "")
    monkeypatch.setattr(tailoring_module, "get_chat_model", lambda **kwargs: seen.append(kwargs) or object())

    state = {
        "retrieved_jobs": [{"id": 42, "title": "Backend Engineer", "company": "Acme", "description": "Build APIs", "extracted_skills": ["Python"]}],
        "gap_analysis": {"resume_skills": ["Python"], "per_job": [{"skills_matched": ["Python"], "skills_missing": []}]},
        "resume_path": "resume.pdf",
        "trace_id": None,
    }
    monkeypatch.setenv("LLM_PROVIDER", "google")
    tailoring_module.tailoring_agent(state)
    assert seen[-1] == {"temperature": 0.1}

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    tailoring_module.tailoring_agent(state)
    assert seen[-1] == {"temperature": 0.1, "num_ctx": 1024, "num_predict": 350}
