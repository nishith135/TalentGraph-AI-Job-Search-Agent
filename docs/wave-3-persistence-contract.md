# TalentGraph Wave 3.0 Persistence Contract

Status: approved for Wave 3.1 implementation. The additive migration and ownership boundary described here are authorized; live application to a shared Supabase project still requires the deployment smoke test and rollback rehearsal below.

## Goal and boundaries

Wave 3 replaces the Wave 2.1 process-local `InMemoryApplicationService` with a multi-user persistence boundary. Supabase Auth is the identity provider, and every application record is owned by the authenticated Supabase user.

The existing shared `job_postings` table and `match_jobs` RPC remain unchanged. Application persistence must use the Supabase Python client and existing RPC conventions; application code must not use raw `psycopg2` or a second database access path.

The first persisted release still has these boundaries:

- external email delivery remains disabled unless separately approved;
- dry-run rendering and approval are persisted as application events;
- no browser automation;
- no cross-user sharing of resumes, proposals, messages, or events;
- no storage of provider credentials in application rows;
- no storage of full uploaded resume PDFs in Postgres.

## Decisions requiring owner approval

The following are explicit review gates before any migration is written or applied:

1. **Auth scope:** approve Supabase Auth as the only identity source and require a valid user JWT on all application endpoints.
2. **Profile scope:** approve one `candidate_profiles` row per Auth user, with no public profile or recruiter access in Wave 3.
3. **Retention:** approve the default retention periods below, especially the proposed 90-day resume-reference retention and one-year application/event retention.
4. **Message privacy:** approve storing the rendered subject/body snapshot, or choose the privacy-minimizing alternative of storing only a hash and redacted preview.
5. **Resume storage:** approve whether managed resume files will later use a private Supabase Storage bucket. This contract stores only an opaque reference and hash in Postgres.
6. **Transition authority:** approve database RPCs as the authority for approve, cancel, and send/dry-run transitions. Direct table updates must not be used by the API.
7. **Delivery state:** approve whether a future real provider may use `sent`, `failed`, and `delivery_unknown`, or whether real delivery remains disabled until a provider-level idempotency design is approved.
8. **Migration execution:** approve the migration order, rollback limits, and test-fixture policy below before applying anything to a shared Supabase project.

Recommended defaults are marked **RECOMMENDED**, but are not owner-approved merely by appearing here.

## Identity and profile model

### Supabase Auth

`auth.users.id` is the canonical user identifier. Application tables reference it with `user_id uuid not null` and `on delete cascade`.

The API must obtain the user from the verified Supabase access token. A client-submitted `user_id`, `email`, or profile identifier is never trusted for ownership. The backend must not accept an Auth claim supplied only in JSON.

For user-facing requests, the Supabase client should be created with the user's access token so PostgREST evaluates RLS as `authenticated`. A server/service-role client may be used only for controlled ingestion or administrative operations and must never be selected from request data.

### `candidate_profiles`

One row per Auth user:

| Column | Type / rule | Purpose |
| --- | --- | --- |
| `user_id` | `uuid primary key references auth.users(id) on delete cascade` | Ownership and identity boundary |
| `display_name` | `text not null`, bounded to 200 characters | Candidate-facing name |
| `default_resume_ref` | `text null` | Opaque private-storage object reference; never a filesystem path |
| `default_resume_sha256` | `text null` | Detect replacement and stale approvals |
| `created_at` | `timestamptz not null default now()` | Audit timestamp |
| `updated_at` | `timestamptz not null default now()` | Profile update timestamp |

Do not duplicate Auth email in this table as an authority. If a display copy is eventually needed, it must be treated as non-authoritative and refreshed from Auth.

Profile creation should be an idempotent authenticated operation, either an approved `SECURITY DEFINER` trigger/function or an API repository call. It must never allow a caller to create a profile for another `user_id`.

## `applications` table

One row is one immutable application proposal snapshot and its current lifecycle state.

| Column | Type / rule | Purpose |
| --- | --- | --- |
| `id` | `uuid primary key default gen_random_uuid()` | Opaque application identifier |
| `user_id` | `uuid not null references auth.users(id) on delete cascade` | RLS owner |
| `job_id` | `text not null` | Existing job identifier, not a foreign key to avoid coupling to provider-specific numeric IDs |
| `source` | `text not null` | Adzuna or future source |
| `source_job_url` | `text null` | Review link, bounded and validated |
| `job_title` | `text not null` | Snapshot for historical accuracy |
| `company` | `text not null` | Snapshot for historical accuracy |
| `recipient_email` | `text not null` | Canonical lower-case recipient |
| `recipient_name` | `text null` | Optional extracted recipient name |
| `recipient_source` | `text not null` | Explicit field or labelled text, for auditability |
| `subject` | `text not null` | Approved message snapshot |
| `body` | `text not null` | **Approval required:** full rendered plain-text snapshot |
| `resume_ref` | `text not null` | Opaque managed reference, never an arbitrary local path |
| `resume_sha256` | `text not null` | Binds approval to the exact resume artifact |
| `tailored_resume` | `jsonb not null` | Validated, bounded tailoring snapshot |
| `proposal_fingerprint` | `text not null` | SHA-256 over approved content and references |
| `idempotency_key` | `text not null` | Client/workflow retry key |
| `status` | controlled text/enum, default `ready_for_review` | Current lifecycle state |
| `dry_run` | `boolean not null default true` | Whether the recorded send was non-delivery |
| `approved_at` | `timestamptz null` | Approval timestamp |
| `sent_at` | `timestamptz null` | Dry-run or future provider completion timestamp |
| `failed_at` | `timestamptz null` | Failed attempt timestamp |
| `last_error_code` | `text null` | Safe, non-secret error category only |
| `created_at` | `timestamptz not null default now()` | Creation timestamp |
| `updated_at` | `timestamptz not null default now()` | Transition timestamp |

The application row is immutable as a proposal snapshot after creation. Lifecycle RPCs may update only server-owned transition fields (`status`, timestamps, safe error code, and delivery metadata). Recipient, subject, body, job snapshot, resume reference/hash, tailoring JSON, idempotency key, and fingerprint cannot be edited after creation. A changed proposal requires a new row and new approval.

`tailored_resume` must contain only the validated fields already accepted by `TailoredResumeInput`; it must not become an unbounded document store. Apply a JSON size limit in the API and a database constraint or RPC validation where practical.

## `application_events` table

Append-only audit history for each application:

| Column | Type / rule | Purpose |
| --- | --- | --- |
| `id` | `bigint generated always as identity primary key` | Event ordering within the database |
| `application_id` | `uuid not null references applications(id) on delete cascade` | Parent application |
| `user_id` | `uuid not null references auth.users(id) on delete cascade` | Denormalized RLS key and integrity check |
| `event_type` | controlled text/enum | `prepared`, `approved`, `cancelled`, `dry_run_sent`, `send_failed`, future delivery events |
| `from_status` | controlled text null | Previous lifecycle state |
| `to_status` | controlled text null | New lifecycle state |
| `idempotency_key` | `text null` | Retry correlation, not a secret |
| `metadata` | bounded `jsonb not null default '{}'` | Safe non-sensitive details only |
| `created_at` | `timestamptz not null default now()` | Event time |

The API must not insert arbitrary events directly. Transition RPCs insert the event and update `applications` in one transaction. A trigger or RPC check must ensure `application_events.user_id = applications.user_id`; callers cannot attach an event to another user's application.

Do not put access tokens, provider responses, full resume text, full message bodies, filesystem paths, or exception strings in `metadata`. Store safe codes, attempt numbers, and bounded provider correlation IDs only.

## Lifecycle and idempotency rules

Persist the existing lifecycle:

```text
ready_for_review -> approved -> sent
ready_for_review -> cancelled
approved -> cancelled
approved -> failed
failed -> approved
failed -> cancelled
```

`sent` and `cancelled` are terminal. Wave 3 dry-run calls use `dry_run_sent` and set the application to `sent` only if the owner approves treating a dry-run as a completed workflow; otherwise use a separate `dry_run_complete` state/event. **This is an owner decision.** Recommended default: keep `status=sent` meaning “message rendered/simulated” only in Wave 3 and expose `dry_run=true` clearly, then introduce a distinct `delivered` state before real email.

Required unique constraints:

1. `unique (user_id, idempotency_key)` prevents a retry from creating another proposal for the same user.
2. `unique (user_id, proposal_fingerprint)` prevents equivalent proposals from being duplicated accidentally.
3. A partial unique index on `(user_id, idempotency_key)` for send-attempt records, if a separate delivery-attempt table is added later, prevents concurrent duplicate delivery claims.

The prepare operation must be an upsert-or-return-existing operation keyed by `(user_id, idempotency_key)` and must reject reuse when the incoming fingerprint differs. It must never overwrite the original snapshot.

Approve, cancel, and send/dry-run must be transactional RPCs with a row lock or equivalent atomic conditional update:

- approve only `ready_for_review` or explicitly approved retry from `failed`;
- cancel only non-terminal review/failure states;
- send only `approved` and only once;
- insert the event in the same transaction as the status change;
- return a safe conflict when another transition won the race.

## RLS ownership policies

Enable RLS on `candidate_profiles`, `applications`, and `application_events`. The ownership predicate is:

```sql
user_id = auth.uid()
```

Recommended policy shape:

- `candidate_profiles`: authenticated users may `select` and update only their own row; insert is restricted to the profile-creation function or `user_id = auth.uid()`; delete is disabled from the application API.
- `applications`: authenticated users may `select` only their own rows. Insert/update/delete are denied for direct PostgREST calls; approved RPCs perform validated writes using the caller's `auth.uid()`.
- `application_events`: authenticated users may `select` events only where their application has the same owner. Direct insert/update/delete are denied; transition RPCs append events.

For `SECURITY DEFINER` functions:

- set a fixed, trusted `search_path`;
- qualify every table reference;
- derive the owner from `auth.uid()`;
- reject null/unauthenticated callers;
- validate the parent row and transition server-side;
- return only the minimum required row fields;
- never accept a caller-supplied owner or service-role flag.

Existing `job_postings` read/RPC policies are outside this contract. Application policies must not weaken them or expose application rows through `match_jobs`.

## Retention and deletion

**RECOMMENDED, pending approval:**

- managed resume object: retain while referenced by a profile or application, then delete after a 30-day tombstone/grace period;
- resume reference and SHA-256: retain with the application for one year, then pseudonymize or delete according to the user's deletion request;
- application snapshot and status: retain for one year by default;
- application events: retain for one year with the parent application, then cascade or anonymize;
- full message body: retain for 90 days, unless the owner explicitly chooses one-year audit retention;
- logs/traces: never use them as the source of truth; redact and retain for the shortest operational period.

User deletion must revoke access immediately, delete or anonymize owned profiles/applications/events according to the approved retention policy, and remove private resume objects. Database cascade should handle owned rows; Storage cleanup requires a separate controlled job and must not be performed by a user-provided path.

## Indexes and constraints

Recommended indexes:

- `applications(user_id, created_at desc)` for history;
- `applications(user_id, status, updated_at desc)` for dashboard filters;
- `applications(user_id, job_id, source)` for job-level lookup;
- unique `(user_id, idempotency_key)`;
- unique `(user_id, proposal_fingerprint)`;
- `application_events(application_id, created_at, id)` for timeline reads;
- `application_events(user_id, created_at desc)` for owner-scoped auditing.

Add bounded `check` constraints for status/event values and non-negative/valid timestamps where supported. Do not add a foreign key to `job_postings` until provider/source identity is normalized; existing job IDs are source-dependent.

## Migration order

Each step must be a separate reviewed migration and tested against a disposable Supabase project before production:

1. Confirm current `job_postings` schema/RPC and Auth configuration; no edits.
2. Create `candidate_profiles`, constraints, timestamps, and RLS with deny-by-default policies.
3. Create application status/event types if enums are approved; otherwise use constrained text for safer rollback.
4. Create `applications` and its ownership-safe indexes/uniques.
5. Create `application_events` and append-only ownership policies.
6. Create profile initialization and lifecycle/idempotency RPCs with explicit grants to `authenticated` only.
7. Run fixture tests, RLS cross-user tests, transition race tests, and rollback rehearsal.
8. Deploy repository/API code behind a feature flag, then backfill nothing: current in-memory proposals are intentionally non-durable.
9. Enable persistence for new requests after the read/write smoke test passes.

No migration should alter `match_jobs`, existing job ingestion, job embeddings, or shared job visibility.

## Rollback plan

Before application traffic is enabled, rollback means revoke RPC/API grants and drop only the new Wave 3 objects in reverse dependency order: events, applications, profile functions/policies, then profiles. Dropping these objects is destructive, so production rollback requires an owner-approved backup/export and an explicit confirmation.

After traffic is enabled, prefer forward rollback: disable the persistence feature flag, leave data intact and inaccessible through the API, fix the code, and redeploy. Do not drop tables to recover from an API bug. Existing in-memory behavior may be retained only as an explicit non-durable fallback and must not claim that data was persisted.

## Test fixtures and acceptance checks

Use a disposable Supabase project or local Supabase stack with two Auth users (`user_a`, `user_b`) and two candidate profiles. Fixtures should include:

- one valid application for each user;
- one failed application eligible for re-approval;
- one sent/dry-run application and one cancelled application;
- duplicate idempotency key with the same fingerprint;
- duplicate idempotency key with a different fingerprint;
- tailored JSON at the allowed boundary and an oversized/invalid payload;
- a message containing HTML/control characters to verify API rejection/sanitization;
- a resume reference/hash replacement attempt;
- events with safe metadata only.

Required checks:

1. User A cannot select, approve, cancel, or send User B's application; responses do not disclose existence beyond the chosen safe 404/403 policy.
2. Anonymous requests cannot read or mutate any application/profile/event.
3. A client-supplied `user_id`, status, timestamps, approval time, or event owner is ignored/rejected.
4. Same-user prepare retry returns the original row; changed fingerprint with the same idempotency key conflicts.
5. Concurrent prepare creates one row; concurrent send causes at most one transition/event.
6. Every successful transition has exactly one corresponding event in the same transaction.
7. Direct table writes are denied; approved RPCs enforce lifecycle and ownership.
8. Deleting a user removes or anonymizes owned rows according to the approved retention policy and never affects another user.
9. Existing `match_jobs` and job ingestion tests remain unchanged and passing.
10. No test uses raw `psycopg2`; repository tests mock the Supabase client or use the approved disposable Supabase environment.

## Implementation handoff

The next implementation wave should introduce a repository interface behind the current application service, then add the Supabase implementation and authenticated API dependency. It must not silently mix in-memory and durable records, accept local `resume_path` values as persisted references, or enable real email delivery. The owner must approve the decisions above before the first migration is created.

## Security acceptance gates

Before enabling persistence, the implementation must also pass these adversarial checks:

- Every application endpoint, including `/run` when it processes a user's resume or job request, requires a verified Supabase JWT. Missing, malformed, expired, or wrong-issuer/audience tokens return a stable `401` without leaking details.
- User A cannot read or mutate User B's applications, events, profiles, or resume references. Unknown and cross-user application IDs use the same non-disclosing response policy.
- Ownership is derived from the verified token only. Client-supplied `user_id`, owner IDs, status, timestamps, event types, approval fields, and transition history are rejected or ignored.
- User-facing database calls use the caller's access token so RLS is active. A service-role key is server-only, never returned to clients, never selected from request data, and never used as an authorization substitute.
- Application events are server-generated and append-only for ordinary users. Direct table writes cannot forge transitions or rewrite audit history.
- Concurrent prepare, approve, cancel, and send attempts are tested across two workers/processes; database constraints and transactional transitions, not process-local locks, enforce single ownership and idempotency.
- Resume references resolve only to private, user-owned managed storage records. Arbitrary filesystem paths and cross-user storage objects are rejected.
- Errors expose stable codes and generic messages only; SQL, filesystem paths, JWTs, provider responses, resume text, message bodies, and exception strings are not returned or logged.
