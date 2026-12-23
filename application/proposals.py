"""Recipient extraction and deterministic proposal preparation."""

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any
from uuid import uuid4

from application.errors import ApplicationError
from application.models import ApplicationProposal, Recipient, TailoredResumeInput

_EMAIL = r"[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+"
_LABELLED_EMAIL = re.compile(
    rf"(?im)\b(?:application\s+email|apply\s+email|application\s+contact|contact\s+email|contact|send\s+(?:your\s+)?application\s+to|apply\s+to|email)\s*[:=-]\s*({_EMAIL})\b"
)
_EMAIL_TOKEN = re.compile(rf"(?i)\b({_EMAIL})\b")


def _job_value(job: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in job and job[key] not in (None, ""):
            return job[key]
    return None


def _candidate_emails(value: Any) -> list[str]:
    if not isinstance(value, str):
        return []
    return [match.group(1).lower() for match in _EMAIL_TOKEN.finditer(value)]


def extract_recipient(job: Mapping[str, Any]) -> Recipient:
    """Extract one recipient only from explicit or clearly labelled job data."""
    explicit: list[tuple[str, str]] = []
    for key in ("apply_email", "application_email"):
        value = job.get(key)
        emails = _candidate_emails(value)
        if not emails or len(set(emails)) != 1:
            if value not in (None, ""):
                    raise ApplicationError("invalid_recipient", "A single explicit application recipient is required.")
            continue
        explicit.append((emails[0], f"explicit job field: {key}"))

    labelled: list[str] = []
    for key in ("description", "job_description", "text"):
        value = job.get(key)
        if isinstance(value, str):
            labelled.extend(match.group(1).lower() for match in _LABELLED_EMAIL.finditer(value))

    explicit_addresses = {address for address, _ in explicit}
    labelled_addresses = set(labelled)
    all_addresses = explicit_addresses | labelled_addresses
    if len(all_addresses) != 1:
        raise ApplicationError(
            "ambiguous_recipient" if all_addresses else "missing_recipient",
            "A single explicit application recipient is required.",
        )
    address = next(iter(all_addresses))
    reason = next((reason for candidate, reason in explicit if candidate == address), "clearly labelled email text")
    source_url = _job_value(job, "url", "job_url", "redirect_url")
    if source_url is not None and not isinstance(source_url, str):
        source_url = None
    return Recipient(email=address, source_job_url=source_url, extraction_reason=reason)


def _canonical_payload(job: Mapping[str, Any], recipient: Recipient, tailored: TailoredResumeInput, resume_path: str) -> bytes:
    payload = {
        "job_id": str(_job_value(job, "id", "job_id") or ""),
        "source": str(_job_value(job, "source", "provider") or ""),
        "recipient": recipient.email,
        "resume_path": resume_path,
        "tailored": tailored.model_dump(mode="json"),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def prepare_proposal(
    job: Mapping[str, Any],
    tailored_resume: TailoredResumeInput | Mapping[str, Any],
    resume_path: str,
    *,
    proposal_id: str | None = None,
) -> ApplicationProposal:
    """Create a ready-for-review proposal without any external side effect."""
    if not isinstance(job, Mapping) or not job:
        raise ApplicationError("invalid_job", "A matched job is required.")
    if not isinstance(resume_path, str) or not resume_path.strip():
        raise ApplicationError("missing_resume", "A tailored resume reference is required.")
    try:
        tailored = tailored_resume if isinstance(tailored_resume, TailoredResumeInput) else TailoredResumeInput.model_validate(tailored_resume)
        recipient = extract_recipient(job)
    except ApplicationError:
        raise
    except (TypeError, ValueError):
        raise ApplicationError("invalid_tailored_resume", "The tailored resume data is invalid.") from None

    job_id = str(_job_value(job, "id", "job_id") or "").strip()
    source = str(_job_value(job, "source", "provider") or "").strip()
    title = str(_job_value(job, "title", "job_title") or tailored.job_title).strip()
    company = str(_job_value(job, "company", "employer") or tailored.company).strip()
    if not job_id or not source or not title or not company:
        raise ApplicationError("incomplete_job", "The matched job is missing required fields.")
    if (
        (tailored.job_id is not None and tailored.job_id != job_id)
        or title != tailored.job_title
        or company != tailored.company
    ):
        raise ApplicationError("resume_mismatch", "The tailored resume does not match the matched job.")

    subject = f"Application for {title} - {company}"
    body = (
        f"Hello {recipient.name or 'Hiring Team'},\n\n"
        f"I am applying for the {title} role at {company}.\n\n"
        f"{tailored.tailored_summary}\n\n"
        + "\n".join(f"- {bullet}" for bullet in tailored.tailored_bullets)
        + "\n\nRegards,\nTalentGraph candidate"
    )
    idempotency_key = hashlib.sha256(_canonical_payload(job, recipient, tailored, resume_path.strip())).hexdigest()
    try:
        return ApplicationProposal(
            proposal_id=proposal_id or uuid4().hex,
            idempotency_key=idempotency_key,
            job_id=job_id,
            source=source,
            source_job_url=recipient.source_job_url,
            job_title=title,
            company=company,
            recipient=recipient,
            subject=subject,
            body=body,
            resume_path=resume_path.strip(),
            tailored_resume=tailored,
        )
    except ValueError:
        raise ApplicationError("invalid_proposal", "The application proposal data is invalid.") from None
