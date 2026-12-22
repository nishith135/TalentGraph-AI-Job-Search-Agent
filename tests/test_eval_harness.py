"""Offline behavioral checks for the eval harness."""

from eval import harness
from eval.harness import run_single_test


class FakeApp:
    def __init__(self, result):
        self.result = result

    def invoke(self, _state):
        return self.result


def test_harness_scores_contracts_without_a_live_model():
    result = run_single_test(
        FakeApp(
            {
                "original_filters": {
                    "seniority": "senior",
                    "location": "Bangalore",
                    "required_skills": ["Python"],
                },
                "gap_analysis": {
                    "total_jobs_analyzed": 2,
                    "missing_skills_summary": {"node.js": 1},
                    "per_job": [{"match_score": 0.8}],
                },
                "retry_count": 0,
                "critique_passed": True,
                "tailored_resumes": [
                    {
                        "job_title": "Backend Engineer",
                        "tailored_summary": "Built Python services.",
                        "tailored_bullets": ["Improved APIs."],
                        "skill_gaps": ["node.js"],
                    }
                ],
            }
        ),
        {
            "id": "FAKE",
            "notes": "offline",
            "query": "senior Python roles in Bangalore",
            "expected_filters": {
                "seniority": "senior",
                "location": "Bangalore",
                "required_skills": ["python"],
            },
            "expected_min_jobs": 2,
            "expected_gaps": ["node.js"],
            "expected_retry_count": 0,
            "expected_critique_pass": True,
            "check_tailoring": True,
            "forbidden_skills": ["node.js"],
        },
    )

    assert result["schema_passed"]
    assert result["filter_passed"]
    assert result["gap_passed"]
    assert result["retry_passed"]
    assert result["critique_passed"]
    assert result["tailoring_passed"]
    assert result["checks_passed"] == result["total_checks"]


def test_harness_entrypoint_returns_failure_for_failed_results(monkeypatch):
    monkeypatch.setattr(
        harness,
        "run_eval_harness",
        lambda: [{"checks_passed": 5, "total_checks": 6}],
    )

    assert harness.main() == 1
