"""Validated data models for reviewable application proposals."""

from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_EMAIL_PATTERN = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")
_SAFE_REFERENCE_PATTERN = re.compile(r"^[^\x00\r\n]+$")


def _valid_email(value: str) -> str:
    candidate = value.strip()
    if len(candidate) > 254 or not _EMAIL_PATTERN.fullmatch(candidate):
        raise ValueError("recipient email is invalid")
    return candidate.lower()


class ApplicationStatus(StrEnum):
    READY_FOR_REVIEW = "ready_for_review"
    APPROVED = "approved"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, validate_assignment=True)


class Recipient(_StrictModel):
    """A recipient extracted from an explicit job application contact."""

    email: str
    name: str | None = Field(default=None, max_length=200)
    source_job_url: str | None = Field(default=None, max_length=2048)
    extraction_reason: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _valid_email(value)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip()
        if any(ord(character) < 32 for character in candidate):
            raise ValueError("recipient name contains control characters")
        return candidate or None


class TailoredResumeInput(_StrictModel):
    """The structured result produced for one job by the tailoring agent."""

    job_id: str | None = Field(default=None, min_length=1, max_length=300)
    job_title: str = Field(min_length=1, max_length=300)
    company: str = Field(min_length=1, max_length=300)
    tailored_summary: str = Field(min_length=1, max_length=6000)
    tailored_bullets: list[str] = Field(min_length=1, max_length=30)
    skill_gaps: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("job_id", "job_title", "company", "tailored_summary")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("tailored_bullets", "skill_gaps")
    @classmethod
    def normalize_list(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values if value.strip()]
        if len(normalized) != len(values):
            raise ValueError("tailored text entries must be non-empty")
        return normalized

    @model_validator(mode="after")
    def reject_skill_gaps_in_resume(self) -> "TailoredResumeInput":
        joined_bullets = "\n".join(self.tailored_bullets)
        content = f"{self.tailored_summary}\n{joined_bullets}"
        normalized_content = re.sub(r"[^a-z0-9]+", " ", content.lower())
        for gap in self.skill_gaps:
            normalized_gap = re.sub(r"[^a-z0-9]+", " ", gap.lower()).strip()
            if normalized_gap and re.search(
                rf"(?<!\w){re.escape(normalized_gap)}(?!\w)",
                normalized_content,
            ):
                raise ValueError("tailored resume contains a declared skill gap")
        return self


class ApplicationProposal(_StrictModel):
    """An in-memory proposal that must be approved before dry-run sending."""

    proposal_id: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=128)
    job_id: str = Field(min_length=1, max_length=300)
    source: str = Field(min_length=1, max_length=200)
    source_job_url: str | None = Field(default=None, max_length=2048)
    job_title: str = Field(min_length=1, max_length=300)
    company: str = Field(min_length=1, max_length=300)
    recipient: Recipient
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=12000)
    resume_path: str = Field(min_length=1, max_length=2048)
    tailored_resume: TailoredResumeInput
    status: ApplicationStatus = ApplicationStatus.READY_FOR_REVIEW
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("proposal_id", "idempotency_key", "job_id", "source", "job_title", "company", "subject", "resume_path")
    @classmethod
    def validate_text(cls, value: str) -> str:
        candidate = value.strip()
        if not _SAFE_REFERENCE_PATTERN.fullmatch(candidate):
            raise ValueError("proposal contains invalid text")
        return candidate

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        candidate = value.strip()
        if not candidate or "\x00" in candidate or "\r" in candidate:
            raise ValueError("proposal body is invalid")
        return candidate

    @field_validator("resume_path")
    @classmethod
    def validate_resume_reference(cls, value: str) -> str:
        if value.startswith(("http://", "https://")):
            raise ValueError("resume reference must be local or managed")
        if value.startswith("managed://"):
            return value
        normalized = value.replace("\\", "/")
        if normalized.startswith("/") or re.match(r"^[A-Za-z]:/", normalized):
            raise ValueError("resume reference must be relative or managed")
        parts = normalized.split("/")
        if ".." in parts:
            raise ValueError("resume reference cannot traverse directories")
        return value


class ApplicationApproval(_StrictModel):
    proposal_id: str = Field(min_length=1, max_length=200)
    approved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DryRunMessage(_StrictModel):
    to: str
    subject: str
    body: str
    resume_path: str


class SendResult(_StrictModel):
    proposal_id: str
    idempotency_key: str
    status: ApplicationStatus
    dry_run: bool = True
    rendered_message: DryRunMessage
    sent_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
