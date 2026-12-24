"""Ownership-aware PostgreSQL persistence for application proposals."""

from collections.abc import Mapping
from datetime import datetime, timezone
import json
import os
import re
from threading import RLock
from typing import Any, Callable, Protocol
from uuid import UUID

from dotenv import load_dotenv

from application.auth import AuthenticatedUser
from application.errors import ApplicationError
from application.models import ApplicationApproval, ApplicationProposal, ApplicationStatus


class ApplicationRepository(Protocol):
    def prepare(self, user: AuthenticatedUser, proposal: ApplicationProposal, resume_sha256: str) -> ApplicationProposal: ...
    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal: ...
    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval: ...
    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal: ...
    def send(self, user: AuthenticatedUser, proposal_id: str) -> dict[str, Any]: ...


class Connection(Protocol):
    def cursor(self) -> Any: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def close(self) -> None: ...


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, AttributeError, TypeError):
        raise ApplicationError("invalid_user", "The authenticated user is invalid.") from None


def _connection_from_database_url() -> Connection:
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ApplicationError("persistence_error", "Application persistence is unavailable.")
    try:
        import psycopg  # type: ignore[import-not-found]

        return psycopg.connect(database_url)
    except ImportError:
        try:
            import psycopg2  # type: ignore[import-not-found]

            return psycopg2.connect(database_url)
        except ImportError as error:
            raise ApplicationError("persistence_error", "A PostgreSQL driver is not installed.") from error
        except Exception as error:
            raise ApplicationError("persistence_error", "Application persistence is unavailable.") from error
    except Exception as error:
        raise ApplicationError("persistence_error", "Application persistence is unavailable.") from error


def _row(cursor: Any) -> Mapping[str, Any] | None:
    value = cursor.fetchone()
    if value is None:
        return None
    if isinstance(value, Mapping):
        return value
    description = getattr(cursor, "description", None) or []
    names = [item[0] for item in description]
    return dict(zip(names, value, strict=False)) if names else None


def _validate_resume(resume_path: str, resume_sha256: str, user_id: str) -> None:
    owner_id = _uuid(user_id)
    prefix = f"managed://{owner_id}/"
    if not resume_path.startswith(prefix):
        raise ApplicationError("managed_resume_required", "A managed resume reference is required.")
    if not isinstance(resume_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", resume_sha256):
        raise ApplicationError("invalid_proposal", "A valid resume fingerprint is required.")
    if resume_path != f"{prefix}{resume_sha256}.pdf":
        raise ApplicationError("invalid_proposal", "The resume reference does not match its fingerprint.")


def _recipient_source(reason: str) -> str:
    if reason.startswith("explicit job field: "):
        return reason.removeprefix("explicit job field: ")
    if reason == "clearly labelled email text":
        return "description_label"
    return reason if reason in {"apply_email", "application_email", "description_label", "text_label"} else "text_label"


def proposal_from_row(row: Mapping[str, Any]) -> ApplicationProposal:
    """Convert only server-returned fields into the existing validated model."""
    try:
        tailored = row["tailored_resume"]
        if isinstance(tailored, str):
            tailored = json.loads(tailored)
        return ApplicationProposal(
            proposal_id=str(row["id"]),
            idempotency_key=str(row["idempotency_key"]),
            job_id=str(row["job_id"]),
            source=str(row["source"]),
            source_job_url=row.get("source_job_url"),
            job_title=str(row["job_title"]),
            company=str(row["company"]),
            recipient={
                "email": row["recipient_email"],
                "name": row.get("recipient_name"),
                "source_job_url": row.get("source_job_url"),
                "extraction_reason": row.get("recipient_source", "persisted recipient"),
            },
            subject=str(row["subject"]),
            body=str(row["body"]),
            resume_path=str(row["resume_ref"]),
            tailored_resume=tailored,
            status=ApplicationStatus(str(row.get("status", ApplicationStatus.READY_FOR_REVIEW))),
            created_at=row["created_at"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        raise ApplicationError("persistence_error", "The persisted application data is invalid.") from None


class PostgresApplicationRepository:
    """Use parameterized SQL and the verified JWT subject for every ownership check."""

    def __init__(self, connection_factory: Callable[[], Connection] = _connection_from_database_url) -> None:
        self._connection_factory = connection_factory

    @staticmethod
    def _ensure_user(cursor: Any, user: AuthenticatedUser) -> None:
        cursor.execute(
            "INSERT INTO app_users (id, email, display_name) VALUES (%s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET email = COALESCE(EXCLUDED.email, app_users.email)",
            (
                _uuid(user.user_id),
                user.email or f"{_uuid(user.user_id)}@local.invalid",
                user.display_name or "TalentGraph User",
            ),
        )

    @staticmethod
    def _owned_row(cursor: Any, user: AuthenticatedUser, proposal_id: str) -> Mapping[str, Any] | None:
        cursor.execute(
            "SELECT * FROM applications WHERE id = %s AND user_id = %s",
            (proposal_id, _uuid(user.user_id)),
        )
        return _row(cursor)

    def _run(self, operation: Callable[[Any, Connection], Any]) -> Any:
        connection: Connection | None = None
        try:
            connection = self._connection_factory()
            result = operation(connection.cursor(), connection)
            connection.commit()
            return result
        except ApplicationError:
            if connection is not None:
                connection.rollback()
            raise
        except Exception as error:
            if connection is not None:
                connection.rollback()
            raise ApplicationError("persistence_error", "Application persistence is unavailable.") from error
        finally:
            if connection is not None:
                connection.close()

    def prepare(self, user: AuthenticatedUser, proposal: ApplicationProposal, resume_sha256: str) -> ApplicationProposal:
        _validate_resume(proposal.resume_path, resume_sha256, user.user_id)

        def operation(cursor: Any, _connection: Connection) -> ApplicationProposal:
            owner_id = _uuid(user.user_id)
            self._ensure_user(cursor, user)
            cursor.execute(
                """INSERT INTO applications (
                    user_id, job_id, source, source_job_url, job_title, company,
                    recipient_email, recipient_name, recipient_source, subject, body,
                    resume_ref, resume_sha256, tailored_resume, proposal_fingerprint,
                    idempotency_key, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (user_id, idempotency_key) DO NOTHING
                RETURNING *""",
                (
                    owner_id, proposal.job_id, proposal.source, proposal.source_job_url,
                    proposal.job_title, proposal.company, proposal.recipient.email,
                    proposal.recipient.name, _recipient_source(proposal.recipient.extraction_reason),
                    proposal.subject, proposal.body, proposal.resume_path, resume_sha256,
                    json.dumps(proposal.tailored_resume.model_dump(mode="json")),
                    proposal.idempotency_key, proposal.idempotency_key, proposal.status.value,
                ),
            )
            saved = _row(cursor)
            inserted = saved is not None
            if saved is None:
                cursor.execute(
                    "SELECT * FROM applications WHERE user_id = %s AND idempotency_key = %s",
                    (owner_id, proposal.idempotency_key),
                )
                saved = _row(cursor)
            if saved is None:
                raise ApplicationError("persistence_error", "The application could not be saved.")
            if str(saved.get("proposal_fingerprint")) != proposal.idempotency_key:
                raise ApplicationError("idempotency_conflict", "The idempotency key is already in use.")
            if inserted:
                cursor.execute(
                    "INSERT INTO application_events (application_id, user_id, event_type, to_status, idempotency_key) VALUES (%s, %s, 'prepared', 'ready_for_review', %s)",
                    (saved["id"], owner_id, proposal.idempotency_key),
                )
            return proposal_from_row(saved)

        return self._run(operation)

    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        def operation(cursor: Any, _connection: Connection) -> ApplicationProposal:
            row = self._owned_row(cursor, user, proposal_id)
            if row is None:
                raise ApplicationError("not_found", "Application proposal was not found.")
            return proposal_from_row(row)

        return self._run(operation)

    def _transition(
        self,
        user: AuthenticatedUser,
        proposal_id: str,
        target: ApplicationStatus,
        allowed: tuple[ApplicationStatus, ...],
    ) -> Mapping[str, Any]:
        def operation(cursor: Any, _connection: Connection) -> Mapping[str, Any]:
            owner_id = _uuid(user.user_id)
            self._ensure_user(cursor, user)
            current = self._owned_row(cursor, user, proposal_id)
            if current is None:
                raise ApplicationError("not_found", "Application proposal was not found.")
            current_status = str(current.get("status"))
            if target is ApplicationStatus.SENT and current_status == ApplicationStatus.SENT.value:
                raise ApplicationError("duplicate_send", "This application has already been sent.")
            if current_status not in {item.value for item in allowed}:
                raise ApplicationError("invalid_transition", "This proposal cannot be changed in its current state.")
            placeholders = ", ".join(["%s"] * len(allowed))
            timestamp_column = "approved_at" if target is ApplicationStatus.APPROVED else "sent_at" if target is ApplicationStatus.SENT else None
            timestamp_sql = f", {timestamp_column} = CURRENT_TIMESTAMP" if timestamp_column else ""
            cursor.execute(
                f"UPDATE applications SET status = %s, updated_at = CURRENT_TIMESTAMP{timestamp_sql} "
                f"WHERE id = %s AND user_id = %s AND status IN ({placeholders}) RETURNING *",
                (target.value, proposal_id, owner_id, *(item.value for item in allowed)),
            )
            row = _row(cursor)
            if row is not None:
                event_type = "approved" if target is ApplicationStatus.APPROVED else "cancelled" if target is ApplicationStatus.CANCELLED else "dry_run_sent"
                cursor.execute(
                    "INSERT INTO application_events (application_id, user_id, event_type, from_status, to_status) VALUES (%s, %s, %s, %s, %s)",
                    (proposal_id, owner_id, event_type, current_status, target.value),
                )
                return row
            raise ApplicationError("invalid_transition", "This proposal cannot be changed in its current state.")

        return self._run(operation)

    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval:
        row = self._transition(user, proposal_id, ApplicationStatus.APPROVED, (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.FAILED))
        return ApplicationApproval(proposal_id=str(row["id"]), approved_at=row.get("approved_at") or datetime.now(timezone.utc))

    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        return proposal_from_row(self._transition(user, proposal_id, ApplicationStatus.CANCELLED, (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.APPROVED, ApplicationStatus.FAILED)))

    def send(self, user: AuthenticatedUser, proposal_id: str) -> dict[str, Any]:
        row = self._transition(user, proposal_id, ApplicationStatus.SENT, (ApplicationStatus.APPROVED,))
        return {"proposal": proposal_from_row(row), "dry_run": True}


class InMemoryApplicationRepository:
    """Offline fake with the same ownership and idempotency rules as persistence."""

    def __init__(self) -> None:
        self._proposals: dict[str, tuple[str, ApplicationProposal]] = {}
        self._lock = RLock()

    def prepare(self, user: AuthenticatedUser, proposal: ApplicationProposal, resume_sha256: str) -> ApplicationProposal:
        _validate_resume(proposal.resume_path, resume_sha256, user.user_id)
        with self._lock:
            existing = next((item for owner, item in self._proposals.values() if owner == user.user_id and item.idempotency_key == proposal.idempotency_key), None)
            if existing is not None:
                return existing
            self._proposals[proposal.proposal_id] = (user.user_id, proposal)
            return proposal

    def _owned(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        record = self._proposals.get(proposal_id)
        if record is None or record[0] != user.user_id:
            raise ApplicationError("not_found", "Application proposal was not found.")
        return record[1]

    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        return self._owned(user, proposal_id)

    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval:
        with self._lock:
            proposal = self._owned(user, proposal_id)
            if proposal.status not in (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.FAILED):
                raise ApplicationError("invalid_transition", "This proposal cannot be approved in its current state.")
            self._proposals[proposal_id] = (user.user_id, proposal.model_copy(update={"status": ApplicationStatus.APPROVED}))
            return ApplicationApproval(proposal_id=proposal_id)

    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        with self._lock:
            proposal = self._owned(user, proposal_id)
            if proposal.status not in (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.APPROVED, ApplicationStatus.FAILED):
                raise ApplicationError("invalid_transition", "This proposal cannot be cancelled in its current state.")
            updated = proposal.model_copy(update={"status": ApplicationStatus.CANCELLED})
            self._proposals[proposal_id] = (user.user_id, updated)
            return updated

    def send(self, user: AuthenticatedUser, proposal_id: str) -> dict[str, Any]:
        with self._lock:
            proposal = self._owned(user, proposal_id)
            if proposal.status is ApplicationStatus.SENT:
                raise ApplicationError("duplicate_send", "This application has already been sent.")
            if proposal.status is not ApplicationStatus.APPROVED:
                raise ApplicationError("approval_required", "The exact proposal must be approved before sending.")
            updated = proposal.model_copy(update={"status": ApplicationStatus.SENT})
            self._proposals[proposal_id] = (user.user_id, updated)
            return {"proposal": updated, "dry_run": True}
