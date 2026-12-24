from pathlib import Path

import pytest

from api.resumes import MAX_RESUME_BYTES, ResumeUploadError, store_resume


USER_ID = "00000000-0000-0000-0000-000000000001"


def test_store_resume_returns_owned_reference_and_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TALENTGRAPH_RESUME_DIR", str(tmp_path))
    stored = store_resume(USER_ID, "candidate.pdf", "application/pdf", b"%PDF-1.7\nresume")

    assert stored.reference.startswith(f"managed://{USER_ID}/")
    assert stored.reference.endswith(f"{stored.sha256}.pdf")
    assert stored.path.read_bytes() == b"%PDF-1.7\nresume"
    assert stored.path.parent == tmp_path / USER_ID


@pytest.mark.parametrize(
    ("filename", "content_type", "content"),
    [
        ("candidate.txt", "text/plain", b"%PDF-1.7"),
        ("candidate.pdf", "application/pdf", b"not a pdf"),
        ("candidate.pdf", "text/plain", b"%PDF-1.7"),
    ],
)
def test_store_resume_rejects_invalid_uploads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    content_type: str,
    content: bytes,
) -> None:
    monkeypatch.setenv("TALENTGRAPH_RESUME_DIR", str(tmp_path))

    with pytest.raises(ResumeUploadError):
        store_resume(USER_ID, filename, content_type, content)


def test_store_resume_rejects_oversized_pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TALENTGRAPH_RESUME_DIR", str(tmp_path))

    with pytest.raises(ResumeUploadError, match="5 MB"):
        store_resume(USER_ID, "candidate.pdf", "application/pdf", b"%PDF-" + b"x" * MAX_RESUME_BYTES)
