"""Offline endpoint tests for the reviewable application workflow."""

import pytest
from fastapi.testclient import TestClient

import api.main as api_module
from application.sending import InMemoryApplicationService


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(api_module, "application_service", InMemoryApplicationService())
    return TestClient(api_module.app)


def _payload() -> dict[str, object]:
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
        "resume_path": "managed://resume-api-1.pdf",
    }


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
