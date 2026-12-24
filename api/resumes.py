"""Bounded, user-scoped local resume storage for the free local deployment."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID


MAX_RESUME_BYTES = 5 * 1024 * 1024


class ResumeUploadError(ValueError):
    """A resume upload did not satisfy the public API contract."""


@dataclass(frozen=True)
class StoredResume:
    reference: str
    sha256: str
    path: Path


def _root() -> Path:
    configured = os.getenv("TALENTGRAPH_RESUME_DIR", "data/resumes").strip()
    if not configured:
        raise ResumeUploadError("resume storage is not configured")
    return Path(configured).resolve()


def store_resume(user_id: str, filename: str | None, content_type: str | None, content: bytes) -> StoredResume:
    """Validate and atomically store one PDF under the verified user's directory."""

    try:
        owner = str(UUID(user_id))
    except (ValueError, TypeError):
        raise ResumeUploadError("resume owner is invalid") from None
    if not isinstance(filename, str) or not filename.lower().endswith(".pdf"):
        raise ResumeUploadError("resume must be a PDF file")
    if content_type not in (None, "application/pdf", "application/octet-stream"):
        raise ResumeUploadError("resume must be a PDF file")
    if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
        raise ResumeUploadError("resume must be a valid PDF file")
    if len(content) > MAX_RESUME_BYTES:
        raise ResumeUploadError("resume must be 5 MB or smaller")

    digest = hashlib.sha256(content).hexdigest()
    owner_dir = _root() / owner
    owner_dir.mkdir(parents=True, exist_ok=True)
    destination = owner_dir / f"{digest}.pdf"
    temporary = destination.with_suffix(".upload")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return StoredResume(f"managed://{owner}/{digest}.pdf", digest, destination)
