from collections.abc import Mapping
from typing import Any, Optional
from fastapi import Depends, FastAPI, UploadFile, File, Form, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from agents.graph import build_graph
from agents.tracer import get_tracer
from application.api_models import (
    ApplicationApprovalResponse,
    ApplicationErrorResponse,
    ApplicationProposalResponse,
    PrepareApplicationRequest,
    SendApplicationRequest,
    SendApplicationResponse,
)
from application.errors import ApplicationError
from application.auth import AuthenticatedUser, get_current_user
from application.sending import ApplicationService
from application.repository import PostgresApplicationRepository
from api.resumes import MAX_RESUME_BYTES, ResumeUploadError, store_resume

app = FastAPI(
    title="TalentGraph API",
    description="Multi-agent job-application assistant backend",
    version="1.0.0"
)

# Enable CORS for localhost (development and UI integration)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return validation errors without echoing submitted sensitive content."""
    del request, exc
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": {
                "code": "invalid_request",
                "message": "Request data is invalid.",
            }
        },
    )

# Compile graph once for performance across requests
graph_app = build_graph()
application_service = ApplicationService(repository=PostgresApplicationRepository())

_APPLICATION_ERROR_STATUS: dict[str, int] = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "duplicate_proposal": status.HTTP_409_CONFLICT,
    "duplicate_send": status.HTTP_409_CONFLICT,
    "approval_required": status.HTTP_409_CONFLICT,
    "invalid_transition": status.HTTP_409_CONFLICT,
    "real_delivery_disabled": status.HTTP_409_CONFLICT,
    "send_failed": status.HTTP_502_BAD_GATEWAY,
    "transition_failed": status.HTTP_409_CONFLICT,
    "persistence_error": status.HTTP_503_SERVICE_UNAVAILABLE,
    "idempotency_conflict": status.HTTP_409_CONFLICT,
    "managed_resume_required": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_user": status.HTTP_401_UNAUTHORIZED,
}

_APPLICATION_ERROR_MESSAGES: dict[str, str] = {
    "not_found": "Application proposal was not found.",
    "duplicate_proposal": "An equivalent application proposal already exists.",
    "duplicate_send": "This application has already been sent.",
    "approval_required": "The exact proposal must be approved before sending.",
    "invalid_transition": "This proposal cannot be changed in its current state.",
    "real_delivery_disabled": "External email delivery is disabled for this workflow.",
    "send_failed": "The application message could not be rendered.",
    "invalid_recipient": "A single valid application recipient is required.",
    "missing_recipient": "A single valid application recipient is required.",
    "ambiguous_recipient": "A single valid application recipient is required.",
    "invalid_tailored_resume": "The tailored resume data is invalid.",
    "invalid_job": "A matched job is required.",
    "missing_resume": "A tailored resume reference is required.",
    "incomplete_job": "The matched job is missing required fields.",
    "resume_mismatch": "The tailored resume does not match the matched job.",
    "invalid_proposal": "The application proposal data is invalid.",
    "transition_failed": "The application transition could not be completed.",
    "persistence_error": "Application persistence is unavailable.",
    "idempotency_conflict": "The idempotency key is already in use.",
    "managed_resume_required": "A managed resume reference is required.",
    "invalid_user": "Authentication is required.",
}

_APPLICATION_JOB_URL_FIELDS = ("url", "job_url", "redirect_url")
_APPLICATION_JOB_CONTACT_FIELDS = ("apply_email", "application_email")


def _text_if_present(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    return candidate or None


def _job_identity(job: Mapping[str, Any]) -> str | None:
    value = job.get("id") or job.get("job_id")
    return _text_if_present(str(value)) if value not in (None, "") else None


def _application_matches(
    matches: object,
    retrieved_jobs: object,
) -> list[dict[str, Any]]:
    """Attach only verified application fields from the retrieved job snapshot."""
    jobs_by_id: dict[str, Mapping[str, Any]] = {}
    if isinstance(retrieved_jobs, list):
        for job in retrieved_jobs:
            if isinstance(job, Mapping):
                job_id = _job_identity(job)
                if job_id is not None:
                    jobs_by_id[job_id] = job

    if not isinstance(matches, list):
        return []

    enriched: list[dict[str, Any]] = []
    for match in matches:
        if not isinstance(match, Mapping):
            continue
        row = dict(match)
        raw_match_id = row.get("job_id") or row.get("id")
        match_id = _text_if_present(str(raw_match_id)) if raw_match_id not in (None, "") else None
        if match_id is not None:
            row["job_id"] = match_id
        job = jobs_by_id.get(match_id or "")
        if job is not None:
            for field in ("source", "description", *_APPLICATION_JOB_CONTACT_FIELDS):
                value = _text_if_present(job.get(field))
                if value is not None:
                    row[field] = value
            for field in _APPLICATION_JOB_URL_FIELDS:
                value = _text_if_present(job.get(field))
                if value is not None:
                    row[field] = value
        enriched.append(row)
    return enriched


def _raise_application_http_error(error: ApplicationError) -> None:
    code = error.code if error.code in _APPLICATION_ERROR_MESSAGES else "application_error"
    message = _APPLICATION_ERROR_MESSAGES.get(code, "The application request could not be completed.")
    raise HTTPException(
        status_code=_APPLICATION_ERROR_STATUS.get(code, status.HTTP_422_UNPROCESSABLE_CONTENT),
        detail=ApplicationErrorResponse(code=code, message=message).model_dump(),
    ) from None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post(
    "/applications/prepare",
    response_model=ApplicationProposalResponse,
    status_code=status.HTTP_201_CREATED,
)
def prepare_application(
    request: PrepareApplicationRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ApplicationProposalResponse:
    """Create a ready-for-review proposal without sending anything."""
    try:
        proposal = application_service.prepare(
            user,
            request.job,
            request.tailored_resume,
            request.resume_path,
            request.resume_sha256,
        )
    except ApplicationError as error:
        _raise_application_http_error(error)
    return ApplicationProposalResponse.from_proposal(proposal)


@app.get(
    "/applications/{proposal_id}",
    response_model=ApplicationProposalResponse,
)
def get_application(
    proposal_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ApplicationProposalResponse:
    try:
        proposal = application_service.get(user, proposal_id)
    except ApplicationError as error:
        _raise_application_http_error(error)
    return ApplicationProposalResponse.from_proposal(proposal)


@app.post(
    "/applications/{proposal_id}/approve",
    response_model=ApplicationApprovalResponse,
)
def approve_application(
    proposal_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ApplicationApprovalResponse:
    try:
        approval = application_service.approve(user, proposal_id)
    except ApplicationError as error:
        _raise_application_http_error(error)
    return ApplicationApprovalResponse.from_approval(approval)


@app.post(
    "/applications/{proposal_id}/send",
    response_model=SendApplicationResponse,
)
def send_application(
    proposal_id: str,
    request: SendApplicationRequest = SendApplicationRequest(),
    user: AuthenticatedUser = Depends(get_current_user),
) -> SendApplicationResponse:
    try:
        result = application_service.send(user, proposal_id, dry_run=request.dry_run)
    except ApplicationError as error:
        _raise_application_http_error(error)
    return SendApplicationResponse.from_result(result)


@app.post(
    "/applications/{proposal_id}/cancel",
    response_model=ApplicationProposalResponse,
)
def cancel_application(
    proposal_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ApplicationProposalResponse:
    try:
        proposal = application_service.cancel(user, proposal_id)
    except ApplicationError as error:
        _raise_application_http_error(error)
    return ApplicationProposalResponse.from_proposal(proposal)


@app.post("/run")
async def run(
    query: str = Form(..., description="Job search query in plain English"),
    resume: Optional[UploadFile] = File(None, description="Candidate resume PDF file"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    if resume is None or not resume.filename:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "resume_required", "message": "Upload a PDF resume before running a match."},
        )
    try:
        content = await resume.read(MAX_RESUME_BYTES + 1)
        stored_resume = store_resume(
            user.user_id,
            resume.filename,
            resume.content_type,
            content,
        )
        resume_path = str(stored_resume.path)

        # Trace via Langfuse if available
        tracer = get_tracer()
        trace = tracer.trace(
            name="talentgraph-api-run",
            input={"query": query, "resume_uploaded": bool(resume)},
            metadata={"source": "api"}
        ) if (tracer and hasattr(tracer, "trace")) else None

        initial_state = {
            "user_query": query,
            "resume_path": resume_path,
            "filters": None,
            "original_filters": None,
            "retrieved_jobs": None,
            "gap_analysis": None,
            "critique_passed": None,
            "critique_feedback": None,
            "retry_count": 0,
            "tailored_resumes": None,
            "final_output": None,
            "trace_id": trace.id if trace else None
        }

        result = graph_app.invoke(initial_state)

        # Update trace
        if trace:
            trace.update(
                output={"final_output": result.get("final_output")},
                metadata={
                    "retry_count": result.get("retry_count"),
                    "critique_feedback": result.get("critique_feedback"),
                    "jobs_analyzed": result.get("gap_analysis", {}).get("total_jobs_analyzed")
                }
            )
            if hasattr(tracer, "flush"):
                tracer.flush()

        gap_analysis = result.get("gap_analysis") or {}
        return {
            "status": "success",
            "filters": result.get("filters"),
            "original_filters": result.get("original_filters"),
            "matches": _application_matches(
                gap_analysis.get("per_job", []),
                result.get("retrieved_jobs"),
            ),
            "skill_gaps": gap_analysis.get("missing_skills_summary", {}),
            "tailored_resumes": result.get("tailored_resumes") or [],
            "retry_count": result.get("retry_count", 0),
            "critique_passed": result.get("critique_passed", False),
            "critique_feedback": result.get("critique_feedback", ""),
            "final_output": result.get("final_output", ""),
            "resume_ref": stored_resume.reference,
            "resume_sha256": stored_resume.sha256,
        }
    except ResumeUploadError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "invalid_resume", "message": str(error)},
        ) from None
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "run_failed", "message": "The job search could not be completed."},
        ) from None

