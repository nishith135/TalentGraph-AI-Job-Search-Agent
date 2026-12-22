"""Stable identity contract for the analysis output consumed by /run."""

from agents import analysis_agent as analysis_module


def test_analysis_preserves_retrieved_database_job_id(monkeypatch) -> None:
    monkeypatch.setattr(analysis_module, "load_resume_text", lambda _path: "Python")
    monkeypatch.setattr(analysis_module, "extract_resume_skills", lambda _text: {"Python"})

    result = analysis_module.analysis_agent({
        "retrieved_jobs": [{
            "id": 42,
            "title": "Backend Engineer",
            "company": "Acme",
            "distance": 0.09,
            "extracted_skills": ["Python"],
        }],
        "resume_path": "resume.pdf",
        "trace_id": None,
    })

    assert result["gap_analysis"]["per_job"] == [{
        "job_id": "42",
        "title": "Backend Engineer",
        "company": "Acme",
        "seniority": "N/A",
        "match_score": 0.91,
        "skills_matched": ["Python"],
        "skills_missing": [],
    }]
