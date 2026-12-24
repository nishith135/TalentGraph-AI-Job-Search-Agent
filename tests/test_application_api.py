"""Offline endpoint tests for the reviewable application workflow."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api.main as api_module
from application.auth import AuthenticatedUser, get_current_user
from application.sending import ApplicationService
from application.repository import InMemoryApplicationRepository


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(
        api_module,
        "application_service",
        ApplicationService(repository=InMemoryApplicationRepository()),
    )
    api_module.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="00000000-0000-0000-0000-000000000001",
        access_token="test-user-a-token",
    )
    yield TestClient(api_module.app)
    api_module.app.dependency_overrides.clear()


def _payload(user_id: str = "00000000-0000-0000-0000-000000000001") -> dict[str, object]:
    resume_sha256 = "a" * 64
    return {
        "job": {
            "id": "api-job-1",
            "source": "adzuna",
            "title": "Backend Engineer",
            "company": "Acme",
            "apply_email": "jobs@acme.example",
            "url": "https://jobs.example/api-job-1",
        },
        "tailored_resume": {
            "job_title": "Backend Engineer",
            "company": "Acme",
            "tailored_summary": "Python engineer building reliable APIs.",
            "tailored_bullets": ["Built REST APIs with Python."],
            "skill_gaps": ["Django"],
        },
        "resume_path": f"managed://{user_id}/{resume_sha256}.pdf",
        "resume_sha256": resume_sha256,
    }


def _resume_upload() -> dict[str, tuple[str, bytes, str]]:
    return {"resume": ("resume.pdf", b"%PDF-1.7\nTalentGraph test resume", "application/pdf")}


def test_prepare_is_reviewable_and_does_not_send(client: TestClient) -> None:
    response = client.post("/applications/prepare", json=_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "ready_for_review"
    assert body["recipient"]["email"] == "jobs@acme.example"

    proposal = body["proposal_id"]
    send_response = client.post(f"/applications/{proposal}/send", json={})
    assert send_response.status_code == 409
    assert send_response.json()["detail"]["code"] == "approval_required"


def test_approval_then_dry_run_send_is_explicit(client: TestClient) -> None:
    prepared = client.post("/applications/prepare", json=_payload()).json()
    proposal_id = prepared["proposal_id"]

    approval = client.post(f"/applications/{proposal_id}/approve")
    assert approval.status_code == 200
    sent = client.post(f"/applications/{proposal_id}/send", json={"dry_run": True})
    assert sent.status_code == 200
    assert sent.json()["status"] == "sent"
    assert sent.json()["dry_run"] is True

    duplicate = client.post(f"/applications/{proposal_id}/send", json={})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "duplicate_send"


def test_real_delivery_and_client_status_override_are_rejected(client: TestClient) -> None:
    payload = _payload()
    payload["status"] = "approved"
    response = client.post("/applications/prepare", json=payload)
    assert response.status_code == 422

    prepared = client.post("/applications/prepare", json=_payload()).json()
    response = client.post(
        f"/applications/{prepared['proposal_id']}/send",
        json={"dry_run": False},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "real_delivery_disabled"
    current = client.get(f"/applications/{prepared['proposal_id']}")
    assert current.status_code == 200
    assert current.json()["status"] == "ready_for_review"


def test_unknown_proposal_returns_safe_error(client: TestClient) -> None:
    response = client.get("/applications/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {
        "detail": {
            "code": "not_found",
            "message": "Application proposal was not found.",
        }
    }


def test_extra_request_fields_are_rejected(client: TestClient) -> None:
    payload = _payload()
    payload["secret"] = "should not be accepted"
    response = client.post("/applications/prepare", json=payload)
    assert response.status_code == 422


def test_resume_fingerprint_is_required_and_validated(client: TestClient) -> None:
    payload = _payload()
    del payload["resume_sha256"]
    assert client.post("/applications/prepare", json=payload).status_code == 422

    payload = _payload()
    payload["resume_sha256"] = "not-a-sha256"
    assert client.post("/applications/prepare", json=payload).status_code == 422


def test_run_requires_authentication() -> None:
    api_module.app.dependency_overrides.clear()
    response = TestClient(api_module.app).post("/run", data={"query": "backend engineer"})
    assert response.status_code == 401


def test_run_requires_a_resume_upload(client: TestClient) -> None:
    response = client.post("/run", data={"query": "backend engineer"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "resume_required"


def test_run_returns_stable_identity_for_real_per_job_and_tailored_shapes(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("TALENTGRAPH_RESUME_DIR", str(tmp_path))
    class FakeGraph:
        def invoke(self, _state: dict[str, object]) -> dict[str, object]:
            return {
                "retrieved_jobs": [{
                    "id": 42,
                    "source": "adzuna",
                    "redirect_url": "https://jobs.example/42",
                    "description": "Apply by email to jobs@acme.example.",
                    "apply_email": "jobs@acme.example",
                }],
                "gap_analysis": {
                    "per_job": [{
                        "job_id": "42",
                        "title": "Backend Engineer",
                        "company": "Acme",
                        "seniority": "mid-level",
                        "match_score": 0.91,
                        "skills_matched": ["Python"],
                        "skills_missing": ["Kubernetes"],
                    }],
                    "missing_skills_summary": {"Kubernetes": 1},
                },
                "tailored_resumes": [{
                    "job_id": "42",
                    "job_title": "Backend Engineer",
                    "company": "Acme",
                    "tailored_summary": "Python engineer.",
                    "tailored_bullets": ["Built APIs."],
                    "skill_gaps": ["Kubernetes"],
                }],
            }

    monkeypatch.setattr(api_module, "graph_app", FakeGraph())
    response = client.post("/run", data={"query": "backend engineer"}, files=_resume_upload())

    assert response.status_code == 200
    body = response.json()
    assert body["matches"][0]["job_id"] == "42"
    assert body["matches"][0]["source"] == "adzuna"
    assert body["matches"][0]["redirect_url"] == "https://jobs.example/42"
    assert body["matches"][0]["description"] == "Apply by email to jobs@acme.example."
    assert body["matches"][0]["apply_email"] == "jobs@acme.example"
    assert body["tailored_resumes"][0]["job_id"] == "42"
    assert body["resume_ref"].startswith("managed://00000000-0000-0000-0000-000000000001/")
    assert len(body["resume_sha256"]) == 64


def test_run_omits_absent_application_fields(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TALENTGRAPH_RESUME_DIR", str(tmp_path))
    class FakeGraph:
        def invoke(self, _state: dict[str, object]) -> dict[str, object]:
            return {
                "retrieved_jobs": [{"id": 42, "source": "adzuna"}],
                "gap_analysis": {"per_job": [{"job_id": "42", "title": "Backend Engineer", "company": "Acme"}]},
            }

    monkeypatch.setattr(api_module, "graph_app", FakeGraph())
    match = client.post("/run", data={"query": "backend engineer"}, files=_resume_upload()).json()["matches"][0]
    assert match["source"] == "adzuna"
    assert "redirect_url" not in match
    assert "description" not in match
    assert "apply_email" not in match
    assert "application_email" not in match


def test_prepare_rejects_missing_recipient(client: TestClient) -> None:
    payload = _payload()
    payload["job"] = {key: value for key, value in payload["job"].items() if key != "apply_email"}
    response = client.post("/applications/prepare", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "missing_recipient"


@pytest.mark.parametrize("field", ["job_id", "job_title", "company"])
def test_prepare_rejects_mismatched_tailored_resume(client: TestClient, field: str) -> None:
    payload = _payload()
    payload["tailored_resume"][field] = "another-job"
    response = client.post("/applications/prepare", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "resume_mismatch"


def test_missing_authentication_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    api_module.app.dependency_overrides.clear()
    response = TestClient(api_module.app).get("/applications/does-not-exist")
    assert response.status_code == 401
    assert response.json() == {
        "detail": {"code": "unauthorized", "message": "Authentication is required."}
    }


def test_invalid_authentication_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from application import auth as auth_module

    class RejectingVerifier:
        def verify(self, access_token: str) -> AuthenticatedUser:
            raise auth_module.AuthenticationError("bad token")

    monkeypatch.setattr(auth_module, "auth_verifier", RejectingVerifier())
    api_module.app.dependency_overrides.clear()
    response = TestClient(api_module.app).get(
        "/applications/does-not-exist",
        headers={"Authorization": "Bearer invalid"},
    )
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"


def test_cross_user_access_is_not_disclosed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    prepared = client.post("/applications/prepare", json=_payload()).json()
    proposal_id = prepared["proposal_id"]
    api_module.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="00000000-0000-0000-0000-000000000002",
        access_token="test-user-b-token",
    )
    response = client.get(f"/applications/{proposal_id}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "not_found"
    assert client.post(f"/applications/{proposal_id}/approve").status_code == 404
    assert client.post(f"/applications/{proposal_id}/cancel").status_code == 404
    assert client.post(f"/applications/{proposal_id}/send", json={}).status_code == 404


def test_cross_user_resume_reference_is_rejected(client: TestClient) -> None:
    api_module.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="00000000-0000-0000-0000-000000000002",
        access_token="test-user-b-token",
    )
    response = client.post("/applications/prepare", json=_payload())
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "managed_resume_required"


def test_idempotent_prepare_returns_same_owned_proposal(client: TestClient) -> None:
    first = client.post("/applications/prepare", json=_payload())
    second = client.post("/applications/prepare", json=_payload())
    assert first.status_code == second.status_code == 201
    assert first.json()["proposal_id"] == second.json()["proposal_id"]
    assert first.json()["idempotency_key"] == second.json()["idempotency_key"]
    assert second.json()["status"] == "ready_for_review"


def test_idempotency_is_scoped_to_owner(client: TestClient) -> None:
    first = client.post("/applications/prepare", json=_payload()).json()
    api_module.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="00000000-0000-0000-0000-000000000002",
        access_token="test-user-b-token",
    )
    second = client.post(
        "/applications/prepare",
        json=_payload("00000000-0000-0000-0000-000000000002"),
    ).json()
    assert first["proposal_id"] != second["proposal_id"]
