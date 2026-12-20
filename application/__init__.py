"""In-memory, dry-run application proposal workflow."""

from application.errors import ApplicationError
from application.models import (
    ApplicationApproval,
    ApplicationProposal,
    ApplicationStatus,
    DryRunMessage,
    Recipient,
    SendResult,
    TailoredResumeInput,
)
from application.proposals import extract_recipient, prepare_proposal
from application.sending import DryRunEmailSender, InMemoryApplicationService

__all__ = [
    "ApplicationApproval",
    "ApplicationError",
    "ApplicationProposal",
    "ApplicationStatus",
    "DryRunEmailSender",
    "DryRunMessage",
    "InMemoryApplicationService",
    "Recipient",
    "SendResult",
    "TailoredResumeInput",
    "extract_recipient",
    "prepare_proposal",
]
