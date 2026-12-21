# Wave 3.1 SQL verification

Run this checklist against a disposable Supabase project or local Supabase stack after applying the migration. Do not run destructive rollback statements against shared or production data.

## Migration smoke test

```sql
select to_regclass('public.candidate_profiles');
select to_regclass('public.applications');
select to_regclass('public.application_events');

select relrowsecurity
from pg_class
where oid in (
  'public.candidate_profiles'::regclass,
  'public.applications'::regclass,
  'public.application_events'::regclass
);
```

All three relations must exist and have `relrowsecurity = true`. Confirm that the existing `job_postings` table and `match_jobs` function are unchanged.

## Two-user ownership checks

Create two disposable Auth users and set the JWT claims in a transaction for each test session. The exact JWT setup depends on the Supabase test harness; the assertions below are the invariant.

```sql
-- As user A, profile and application creation must derive user_id from auth.uid().
select public.initialize_candidate_profile('User A');

-- As user A, direct writes must be denied; use the RPC instead.
insert into public.applications (user_id, job_id, source, job_title, company,
    recipient_email, recipient_source, subject, body, resume_ref,
    resume_sha256, tailored_resume, proposal_fingerprint, idempotency_key)
values (auth.uid(), 'job-a', 'test', 'Role A', 'Company A', 'a@example.com',
    'apply_email', 'Subject', 'Body', 'resume-a', repeat('a', 64), '{}',
    repeat('b', 64), 'direct-write');
-- Expected: permission denied.

-- As user B, user A's application must be invisible.
select * from public.applications where id = '<user-a-application-id>';
select * from public.application_events where application_id = '<user-a-application-id>';
-- Expected: zero rows, while the fixture proves the rows exist for user A.
```

Repeat the cross-user check for profile reads and for attempts to call approve, cancel, and dry-run send with user B's token. Calls must fail without changing state or creating events.

## Lifecycle and idempotency checks

```sql
-- Prepare the same payload twice as one user.
select public.prepare_application(...);
select public.prepare_application(...);
-- Expected: one application row and one `prepared` event.

-- Reuse the key with a different fingerprint.
select public.prepare_application(... different fingerprint ...);
-- Expected: conflict; original snapshot remains unchanged.

select public.approve_application('<application-id>');
select public.send_application_dry_run('<application-id>', '<exact-fingerprint>');
select public.send_application_dry_run('<application-id>', '<exact-fingerprint>');
-- Expected: one `approved` event, one `dry_run_sent` event, and an idempotent second send.
```

Verify that changing the recipient, body, resume reference/hash, tailored JSON, or proposal fingerprint is rejected by the immutable snapshot trigger. Verify that a stale fingerprint cannot send an approved application.

## Rollback rehearsal

Before applying to a shared project, export the new objects and rehearse a forward rollback by revoking the Wave 3 RPC grants and disabling the feature flag. Dropping objects is intentionally not part of the migration and must require an owner-approved backup/export; if needed, drop in reverse dependency order: event table/functions, application table, profile functions/table, then policies/indexes/triggers.
