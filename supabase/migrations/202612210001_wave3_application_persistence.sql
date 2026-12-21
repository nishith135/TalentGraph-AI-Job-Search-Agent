-- Wave 3.1: multi-user application persistence.
-- Additive only: this migration does not alter existing tables or RPCs.
-- Real email delivery is intentionally not implemented.

begin;

create table public.candidate_profiles (
    user_id uuid primary key references auth.users(id) on delete cascade,
    display_name text not null,
    default_resume_ref text,
    default_resume_sha256 text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint candidate_profiles_display_name_length
        check (char_length(display_name) between 1 and 200),
    constraint candidate_profiles_display_name_no_controls
        check (display_name !~ '[[:cntrl:]]'),
    constraint candidate_profiles_resume_ref_length
        check (default_resume_ref is null or char_length(default_resume_ref) between 1 and 1024),
    constraint candidate_profiles_resume_ref_no_path
        check (default_resume_ref is null or (default_resume_ref !~ '[[:cntrl:]]' and default_resume_ref not like '%..%')),
    constraint candidate_profiles_resume_hash_format
        check (default_resume_sha256 is null or default_resume_sha256 ~ '^[0-9a-f]{64}$')
);

create table public.applications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    job_id text not null,
    source text not null,
    source_job_url text,
    job_title text not null,
    company text not null,
    recipient_email text not null,
    recipient_name text,
    recipient_source text not null,
    subject text not null,
    body text not null,
    resume_ref text not null,
    resume_sha256 text not null,
    tailored_resume jsonb not null,
    proposal_fingerprint text not null,
    idempotency_key text not null,
    status text not null default 'ready_for_review',
    dry_run boolean not null default true,
    approved_at timestamptz,
    sent_at timestamptz,
    failed_at timestamptz,
    last_error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint applications_status_allowed
        check (status in ('ready_for_review', 'approved', 'sent', 'cancelled', 'failed')),
    constraint applications_job_id_length
        check (char_length(job_id) between 1 and 512 and job_id !~ '[[:cntrl:]]'),
    constraint applications_source_length
        check (char_length(source) between 1 and 100 and source !~ '[[:cntrl:]]'),
    constraint applications_url_length
        check (source_job_url is null or char_length(source_job_url) <= 2048),
    constraint applications_job_title_length
        check (char_length(job_title) between 1 and 500 and job_title !~ '[[:cntrl:]]'),
    constraint applications_company_length
        check (char_length(company) between 1 and 500 and company !~ '[[:cntrl:]]'),
    constraint applications_recipient_email_format
        check (recipient_email ~* '^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$'),
    constraint applications_recipient_source_allowed
        check (recipient_source in ('apply_email', 'application_email', 'description_label', 'text_label')),
    constraint applications_subject_length
        check (char_length(subject) between 1 and 500 and subject !~ '[[:cntrl:]]'),
    constraint applications_body_length
        check (char_length(body) between 1 and 20000),
    constraint applications_resume_ref_length
        check (char_length(resume_ref) between 1 and 1024 and resume_ref !~ '[[:cntrl:]]' and resume_ref not like '%..%'),
    constraint applications_resume_hash_format
        check (resume_sha256 ~ '^[0-9a-f]{64}$'),
    constraint applications_fingerprint_format
        check (proposal_fingerprint ~ '^[0-9a-f]{64}$'),
    constraint applications_idempotency_key_length
        check (char_length(idempotency_key) between 1 and 256 and idempotency_key !~ '[[:cntrl:]]'),
    constraint applications_tailored_resume_size
        check (pg_column_size(tailored_resume) <= 32768),
    constraint applications_error_code_safe
        check (last_error_code is null or (char_length(last_error_code) between 1 and 100 and last_error_code !~ '[[:cntrl:]]')),
    constraint applications_timestamp_order
        check (approved_at is null or approved_at >= created_at),
    constraint applications_sent_after_approval
        check (sent_at is null or approved_at is not null),
    constraint applications_failed_after_approval
        check (failed_at is null or approved_at is not null)
);

create unique index applications_user_idempotency_key_idx
    on public.applications (user_id, idempotency_key);

create unique index applications_user_proposal_fingerprint_idx
    on public.applications (user_id, proposal_fingerprint);

create index applications_user_created_at_idx
    on public.applications (user_id, created_at desc);

create index applications_user_status_updated_at_idx
    on public.applications (user_id, status, updated_at desc);

create index applications_user_job_idx
    on public.applications (user_id, job_id, source);

create table public.application_events (
    id bigint generated always as identity primary key,
    application_id uuid not null references public.applications(id) on delete cascade,
    user_id uuid not null references auth.users(id) on delete cascade,
    event_type text not null,
    from_status text,
    to_status text,
    idempotency_key text,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    constraint application_events_type_allowed
        check (event_type in ('prepared', 'approved', 'cancelled', 'dry_run_sent', 'send_failed')),
    constraint application_events_from_status_allowed
        check (from_status is null or from_status in ('ready_for_review', 'approved', 'sent', 'cancelled', 'failed')),
    constraint application_events_to_status_allowed
        check (to_status is null or to_status in ('ready_for_review', 'approved', 'sent', 'cancelled', 'failed')),
    constraint application_events_idempotency_key_length
        check (idempotency_key is null or (char_length(idempotency_key) between 1 and 256 and idempotency_key !~ '[[:cntrl:]]')),
    constraint application_events_metadata_object
        check (jsonb_typeof(metadata) = 'object'),
    constraint application_events_metadata_size
        check (pg_column_size(metadata) <= 8192)
);

create index application_events_application_timeline_idx
    on public.application_events (application_id, created_at, id);

create index application_events_user_created_at_idx
    on public.application_events (user_id, created_at desc);

create function public.set_wave3_updated_at()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

create trigger candidate_profiles_set_updated_at
before update on public.candidate_profiles
for each row execute function public.set_wave3_updated_at();

create trigger applications_set_updated_at
before update on public.applications
for each row execute function public.set_wave3_updated_at();

create function public.prevent_application_snapshot_mutation()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
    if new.id is distinct from old.id
        or new.user_id is distinct from old.user_id
        or new.job_id is distinct from old.job_id
        or new.source is distinct from old.source
        or new.source_job_url is distinct from old.source_job_url
        or new.job_title is distinct from old.job_title
        or new.company is distinct from old.company
        or new.recipient_email is distinct from old.recipient_email
        or new.recipient_name is distinct from old.recipient_name
        or new.recipient_source is distinct from old.recipient_source
        or new.subject is distinct from old.subject
        or new.body is distinct from old.body
        or new.resume_ref is distinct from old.resume_ref
        or new.resume_sha256 is distinct from old.resume_sha256
        or new.tailored_resume is distinct from old.tailored_resume
        or new.proposal_fingerprint is distinct from old.proposal_fingerprint
        or new.idempotency_key is distinct from old.idempotency_key
        or new.created_at is distinct from old.created_at then
        raise exception using errcode = '42501', message = 'application proposal snapshot is immutable';
    end if;
    return new;
end;
$$;

create trigger applications_snapshot_immutable
before update on public.applications
for each row execute function public.prevent_application_snapshot_mutation();

create function public.prevent_application_event_mutation()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
    raise exception using errcode = '42501', message = 'application events are append-only';
end;
$$;

create trigger application_events_append_only
before update or delete on public.application_events
for each row execute function public.prevent_application_event_mutation();

create function public.ensure_application_event_owner()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
declare
    v_application_user_id uuid;
begin
    select user_id into v_application_user_id
    from public.applications
    where id = new.application_id;

    if v_application_user_id is null or new.user_id is distinct from v_application_user_id then
        raise exception using errcode = '42501', message = 'application event owner mismatch';
    end if;
    return new;
end;
$$;

create trigger application_events_owner_consistent
before insert on public.application_events
for each row execute function public.ensure_application_event_owner();

alter table public.candidate_profiles enable row level security;
alter table public.applications enable row level security;
alter table public.application_events enable row level security;

-- Authenticated users can read only their own data. All writes go through RPCs.
create policy candidate_profiles_select_own
on public.candidate_profiles for select to authenticated
using (user_id = (select auth.uid()));

create policy applications_select_own
on public.applications for select to authenticated
using (user_id = (select auth.uid()));

create policy application_events_select_own
on public.application_events for select to authenticated
using (user_id = (select auth.uid()));

revoke all on public.candidate_profiles from anon, authenticated;
revoke all on public.applications from anon, authenticated;
revoke all on public.application_events from anon, authenticated;
grant select on public.candidate_profiles to authenticated;
grant select on public.applications to authenticated;
grant select on public.application_events to authenticated;

create function public.wave3_current_user_id()
returns uuid
language sql
stable
security invoker
set search_path = pg_catalog, public
as $$
    select auth.uid();
$$;

create function public.initialize_candidate_profile(
    p_display_name text,
    p_default_resume_ref text default null,
    p_default_resume_sha256 text default null
)
returns public.candidate_profiles
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_user_id uuid := auth.uid();
    v_profile public.candidate_profiles;
begin
    if v_user_id is null then
        raise exception using errcode = '42501', message = 'authentication required';
    end if;

    insert into public.candidate_profiles (user_id, display_name, default_resume_ref, default_resume_sha256)
    values (v_user_id, p_display_name, p_default_resume_ref, p_default_resume_sha256)
    on conflict (user_id) do update
        set display_name = excluded.display_name,
            default_resume_ref = excluded.default_resume_ref,
            default_resume_sha256 = excluded.default_resume_sha256
    returning * into v_profile;

    return v_profile;
end;
$$;

create function public.prepare_application(
    p_job_id text,
    p_source text,
    p_source_job_url text,
    p_job_title text,
    p_company text,
    p_recipient_email text,
    p_recipient_name text,
    p_recipient_source text,
    p_subject text,
    p_body text,
    p_resume_ref text,
    p_resume_sha256 text,
    p_tailored_resume jsonb,
    p_proposal_fingerprint text,
    p_idempotency_key text
)
returns public.applications
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_user_id uuid := auth.uid();
    v_application public.applications;
begin
    if v_user_id is null then
        raise exception using errcode = '42501', message = 'authentication required';
    end if;

    insert into public.applications (
        user_id, job_id, source, source_job_url, job_title, company,
        recipient_email, recipient_name, recipient_source, subject, body,
        resume_ref, resume_sha256, tailored_resume, proposal_fingerprint,
        idempotency_key
    ) values (
        v_user_id, p_job_id, p_source, p_source_job_url, p_job_title, p_company,
        lower(p_recipient_email), p_recipient_name, p_recipient_source, p_subject, p_body,
        p_resume_ref, p_resume_sha256, p_tailored_resume, p_proposal_fingerprint,
        p_idempotency_key
    )
    on conflict (user_id, idempotency_key) do nothing
    returning * into v_application;

    if v_application.id is null then
        select * into v_application
        from public.applications
        where user_id = v_user_id and idempotency_key = p_idempotency_key
        for update;

        if v_application.proposal_fingerprint <> p_proposal_fingerprint then
            raise exception using errcode = '23505', message = 'idempotency key already used for a different proposal';
        end if;
    else
        insert into public.application_events (
            application_id, user_id, event_type, from_status, to_status,
            idempotency_key, metadata
        ) values (
            v_application.id, v_user_id, 'prepared', null,
            v_application.status, p_idempotency_key, '{}'::jsonb
        );
    end if;

    return v_application;
end;
$$;

create function public.approve_application(p_application_id uuid)
returns public.applications
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_user_id uuid := auth.uid();
    v_application public.applications;
begin
    if v_user_id is null then
        raise exception using errcode = '42501', message = 'authentication required';
    end if;

    select * into v_application
    from public.applications
    where id = p_application_id and user_id = v_user_id
    for update;

    if v_application.id is null then
        raise exception using errcode = '22023', message = 'application not found';
    end if;
    if v_application.status = 'approved' then
        return v_application;
    end if;
    if v_application.status not in ('ready_for_review', 'failed') then
        raise exception using errcode = '55000', message = 'application cannot be approved in its current state';
    end if;

    update public.applications
    set status = 'approved', approved_at = now(), failed_at = null,
        last_error_code = null
    where id = v_application.id;

    insert into public.application_events (
        application_id, user_id, event_type, from_status, to_status, metadata
    ) values (
        v_application.id, v_user_id, 'approved', v_application.status, 'approved', '{}'::jsonb
    );

    select * into v_application from public.applications where id = p_application_id;
    return v_application;
end;
$$;

create function public.cancel_application(p_application_id uuid)
returns public.applications
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_user_id uuid := auth.uid();
    v_application public.applications;
begin
    if v_user_id is null then
        raise exception using errcode = '42501', message = 'authentication required';
    end if;

    select * into v_application
    from public.applications
    where id = p_application_id and user_id = v_user_id
    for update;

    if v_application.id is null then
        raise exception using errcode = '22023', message = 'application not found';
    end if;
    if v_application.status = 'cancelled' then
        return v_application;
    end if;
    if v_application.status = 'sent' then
        raise exception using errcode = '55000', message = 'sent applications cannot be cancelled';
    end if;

    update public.applications
    set status = 'cancelled'
    where id = v_application.id;

    insert into public.application_events (
        application_id, user_id, event_type, from_status, to_status, metadata
    ) values (
        v_application.id, v_user_id, 'cancelled', v_application.status, 'cancelled', '{}'::jsonb
    );

    select * into v_application from public.applications where id = p_application_id;
    return v_application;
end;
$$;

create function public.send_application_dry_run(
    p_application_id uuid,
    p_expected_proposal_fingerprint text
)
returns public.applications
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_user_id uuid := auth.uid();
    v_application public.applications;
begin
    if v_user_id is null then
        raise exception using errcode = '42501', message = 'authentication required';
    end if;

    select * into v_application
    from public.applications
    where id = p_application_id and user_id = v_user_id
    for update;

    if v_application.id is null then
        raise exception using errcode = '22023', message = 'application not found';
    end if;
    if v_application.proposal_fingerprint <> p_expected_proposal_fingerprint then
        raise exception using errcode = '40001', message = 'proposal fingerprint is stale';
    end if;
    if v_application.status = 'sent' and v_application.dry_run then
        return v_application;
    end if;
    if v_application.status <> 'approved' then
        raise exception using errcode = '55000', message = 'only approved applications can be sent';
    end if;

    update public.applications
    set status = 'sent', dry_run = true, sent_at = now()
    where id = v_application.id;

    insert into public.application_events (
        application_id, user_id, event_type, from_status, to_status, metadata
    ) values (
        v_application.id, v_user_id, 'dry_run_sent', v_application.status, 'sent',
        jsonb_build_object('dry_run', true)
    );

    select * into v_application from public.applications where id = p_application_id;
    return v_application;
end;
$$;

revoke all on function public.wave3_current_user_id() from public;
revoke all on function public.initialize_candidate_profile(text, text, text) from public;
revoke all on function public.prepare_application(text, text, text, text, text, text, text, text, text, text, text, text, jsonb, text, text) from public;
revoke all on function public.approve_application(uuid) from public;
revoke all on function public.cancel_application(uuid) from public;
revoke all on function public.send_application_dry_run(uuid, text) from public;

grant execute on function public.wave3_current_user_id() to authenticated;
grant execute on function public.initialize_candidate_profile(text, text, text) to authenticated;
grant execute on function public.prepare_application(text, text, text, text, text, text, text, text, text, text, text, text, jsonb, text, text) to authenticated;
grant execute on function public.approve_application(uuid) to authenticated;
grant execute on function public.cancel_application(uuid) to authenticated;
grant execute on function public.send_application_dry_run(uuid, text) to authenticated;

comment on table public.candidate_profiles is 'Wave 3 owner profile; one row per Supabase Auth user.';
comment on table public.applications is 'Wave 3 immutable application proposal snapshots; real email delivery is disabled.';
comment on table public.application_events is 'Wave 3 append-only application lifecycle audit events.';

commit;
