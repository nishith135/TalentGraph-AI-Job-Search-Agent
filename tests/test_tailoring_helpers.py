"""Offline tests for tailoring response parsing and sanitization."""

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
