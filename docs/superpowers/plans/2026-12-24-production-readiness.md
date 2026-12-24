# TalentGraph production-readiness plan

## Intent

Make the current TalentGraph product deliver its free, local-first promise: a user uploads their own resume, searches live stored jobs, sees resume-aware matches and gaps, receives per-role tailoring, finds a verified application contact when the posting exposes one, and can review/copy a generated email draft without the system pretending that delivery happened.

## Goals

- Remove the author-specific default resume from the user-facing API path.
- Store uploaded resumes under an authenticated, user-scoped managed reference with a bounded PDF upload contract.
- Return the managed resume reference and SHA-256 with a successful run so the existing application review flow is usable.
- Preserve job URL, description, and contact evidence through local Postgres retrieval.
- Fix the ingestion adapter contract used by the real pipeline.
- Make recruiter/application contact and manual email handoff visible in the dashboard.
- Keep real email delivery and browser automation explicitly out of this free release.
- Update setup and product documentation to match the local Postgres/local-model architecture.

## Non-goals

- No paid email provider, browser automation, or automatic submission.
- No new frontend framework, database migration outside the local schema, or model provider expansion.
- No changes to the skill taxonomy or bulk re-extraction.

## Approach

The chosen approach is a small set of existing-boundary fixes: a single resume-storage helper behind `/run`, the existing `PostgresClient` compatibility surface for retrieval/ingestion, the existing dashboard state and application proposal panel, and contract tests at every trust boundary. A larger account/profile product and real delivery provider are deferred because they would add cost and operational risk without being required for the free manual-email workflow.

## Implementation slices

1. **Resume ownership and API contract**
   - Add bounded PDF validation and user-scoped local managed storage.
   - Require an uploaded resume for `/run` and return `resume_ref`/`resume_sha256`.
   - Ensure failures are generic and temporary files are not leaked.
   - Add API tests for missing, oversized, wrong-type, successful, and cross-user-safe behavior.

2. **Local Postgres job contract**
   - Add the missing `IN` table-query operation used by `pipeline.py`.
   - Include `redirect_url` and contact-bearing description data in `match_jobs` output.
   - Test the adapter and migration-facing retrieval shape without touching the skill taxonomy.

3. **Dashboard manual-email handoff**
   - Carry the returned managed resume identity into session state.
   - Show contact evidence for the selected role, with actionable empty/error states.
   - Add copy/open-email actions for the approved proposal body while keeping send labeled as dry-run.
   - Preserve current Taste layout and accessibility contracts.

4. **Release truth and verification**
   - Reconcile README, PRD, local Postgres docs, env example, and dashboard copy.
   - Run unit/contract tests, eval harness, syntax checks, migration smoke when Docker/Postgres is available, and a local HTTP health check.
   - Review the final diff for secrets, unrelated edits, unbounded input, and claims not backed by a test or operational command.

## Release gate

The project is not described as production-ready unless the full test suite and eval harness pass, the local Postgres smoke check passes against the migrated pgvector database, and the documented local-model setup is reproducible. Real email delivery remains clearly marked as deferred.
