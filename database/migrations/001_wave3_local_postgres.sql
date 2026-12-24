-- Wave 3 local PostgreSQL schema.
-- This is a PostgreSQL-native development path and does not modify Supabase migrations.

begin;

create extension if not exists pgcrypto;
create extension if not exists vector;

create table if not exists public.job_postings (
    id bigserial primary key,
    external_id text not null,
    source text not null,
    title text not null,
    company text,
    location_display text,
    location_area jsonb,
    description text not null default '',
    category text,
    salary_min numeric,
    salary_max numeric,
    salary_is_predicted boolean,
    contract_type text,
    contract_time text,
    created text,
    redirect_url text,
    fetched_at timestamptz,
    extracted_seniority text,
    seniority_confidence numeric,
    extracted_skills jsonb,
    skills_categories text,
    embedding vector(384),
    constraint job_postings_source_external_unique unique (source, external_id)
);

create index if not exists job_postings_embedding_idx
    on public.job_postings using hnsw (embedding vector_cosine_ops);

-- PostgreSQL cannot change a function's OUT-column return type in place. Drop
-- this compatibility function before recreating it when an older local schema
-- predates redirect_url in the result.
drop function if exists public.match_jobs(vector, integer);

create function public.match_jobs(query_embedding vector(384), match_count integer)
returns table (
    id bigint, external_id text, source text, title text, company text,
    location_display text, description text, redirect_url text, extracted_seniority text,
    extracted_skills jsonb, distance double precision
)
language sql stable as $$
    select j.id, j.external_id, j.source, j.title, j.company,
           j.location_display, j.description, j.redirect_url, j.extracted_seniority,
           j.extracted_skills, (j.embedding <=> query_embedding)::double precision
    from public.job_postings j
    where j.embedding is not null
    order by j.embedding <=> query_embedding
    limit match_count;
$$;

create table if not exists public.app_users (
    id uuid primary key default gen_random_uuid(),
    email text not null,
    display_name text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint app_users_email_valid check (email ~* '^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$'),
    constraint app_users_display_name_length check (char_length(display_name) between 1 and 200),
    constraint app_users_display_name_no_controls check (display_name !~ '[[:cntrl:]]')
);

create unique index if not exists app_users_email_unique_idx
    on public.app_users (lower(email));

create table if not exists public.candidate_profiles (
    user_id uuid primary key references public.app_users(id) on delete cascade,
    default_resume_ref text,
    default_resume_sha256 text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint candidate_profiles_resume_ref_valid check (
        default_resume_ref is null or (
            char_length(default_resume_ref) between 1 and 1024
            and default_resume_ref !~ '[[:cntrl:]]'
            and default_resume_ref not like '%..%'
        )
    ),
    constraint candidate_profiles_resume_hash_format check (
        default_resume_sha256 is null or default_resume_sha256 ~ '^[0-9a-f]{64}$'
    )
);

create table if not exists public.applications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.app_users(id) on delete cascade,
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
    constraint applications_status_allowed check (
        status in ('ready_for_review', 'approved', 'sent', 'cancelled', 'failed')
    ),
    constraint applications_job_id_valid check (char_length(job_id) between 1 and 512 and job_id !~ '[[:cntrl:]]'),
    constraint applications_source_valid check (char_length(source) between 1 and 100 and source !~ '[[:cntrl:]]'),
    constraint applications_source_url_valid check (source_job_url is null or char_length(source_job_url) <= 2048),
    constraint applications_job_title_valid check (char_length(job_title) between 1 and 500 and job_title !~ '[[:cntrl:]]'),
    constraint applications_company_valid check (char_length(company) between 1 and 500 and company !~ '[[:cntrl:]]'),
    constraint applications_email_valid check (recipient_email ~* '^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$'),
    constraint applications_recipient_source_allowed check (
        recipient_source in ('apply_email', 'application_email', 'description_label', 'text_label')
    ),
    constraint applications_subject_valid check (char_length(subject) between 1 and 500 and subject !~ '[[:cntrl:]]'),
    constraint applications_body_length check (char_length(body) between 1 and 20000),
    constraint applications_resume_ref_valid check (
        char_length(resume_ref) between 1 and 1024
        and resume_ref !~ '[[:cntrl:]]'
        and resume_ref not like '%..%'
    ),
    constraint applications_resume_hash_format check (resume_sha256 ~ '^[0-9a-f]{64}$'),
    constraint applications_fingerprint_format check (proposal_fingerprint ~ '^[0-9a-f]{64}$'),
    constraint applications_idempotency_key_valid check (
        char_length(idempotency_key) between 1 and 256 and idempotency_key !~ '[[:cntrl:]]'
    ),
    constraint applications_tailored_resume_size check (pg_column_size(tailored_resume) <= 32768),
    constraint applications_error_code_valid check (
        last_error_code is null or (char_length(last_error_code) between 1 and 100 and last_error_code !~ '[[:cntrl:]]')
    ),
    constraint applications_approval_time_valid check (approved_at is null or approved_at >= created_at),
    constraint applications_sent_after_approval check (sent_at is null or approved_at is not null),
    constraint applications_failed_after_approval check (failed_at is null or approved_at is not null)
);

create unique index if not exists applications_user_idempotency_key_idx
    on public.applications (user_id, idempotency_key);
create unique index if not exists applications_user_proposal_fingerprint_idx
    on public.applications (user_id, proposal_fingerprint);
create index if not exists applications_user_created_at_idx
    on public.applications (user_id, created_at desc);
create index if not exists applications_user_status_updated_at_idx
    on public.applications (user_id, status, updated_at desc);
create index if not exists applications_user_job_idx
    on public.applications (user_id, job_id, source);

create table if not exists public.application_events (
    id bigint generated always as identity primary key,
    application_id uuid not null references public.applications(id) on delete cascade,
    user_id uuid not null references public.app_users(id) on delete cascade,
    event_type text not null,
    from_status text,
    to_status text,
    idempotency_key text,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    constraint application_events_type_allowed check (
        event_type in ('prepared', 'approved', 'cancelled', 'dry_run_sent', 'send_failed')
    ),
    constraint application_events_from_status_allowed check (
        from_status is null or from_status in ('ready_for_review', 'approved', 'sent', 'cancelled', 'failed')
    ),
    constraint application_events_to_status_allowed check (
        to_status is null or to_status in ('ready_for_review', 'approved', 'sent', 'cancelled', 'failed')
    ),
    constraint application_events_idempotency_key_valid check (
        idempotency_key is null or (char_length(idempotency_key) between 1 and 256 and idempotency_key !~ '[[:cntrl:]]')
    ),
    constraint application_events_metadata_object check (jsonb_typeof(metadata) = 'object'),
    constraint application_events_metadata_size check (pg_column_size(metadata) <= 8192)
);

create index if not exists application_events_application_timeline_idx
    on public.application_events (application_id, created_at, id);
create index if not exists application_events_user_created_at_idx
    on public.application_events (user_id, created_at desc);

create or replace function public.set_local_updated_at()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

drop trigger if exists app_users_set_updated_at on public.app_users;
create trigger app_users_set_updated_at
before update on public.app_users
for each row execute function public.set_local_updated_at();

drop trigger if exists candidate_profiles_set_updated_at on public.candidate_profiles;
create trigger candidate_profiles_set_updated_at
before update on public.candidate_profiles
for each row execute function public.set_local_updated_at();

drop trigger if exists applications_set_updated_at on public.applications;
create trigger applications_set_updated_at
before update on public.applications
for each row execute function public.set_local_updated_at();

create or replace function public.prevent_application_snapshot_mutation()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
    if row(
        new.user_id, new.job_id, new.source, new.source_job_url, new.job_title, new.company,
        new.recipient_email, new.recipient_name, new.recipient_source, new.subject, new.body,
        new.resume_ref, new.resume_sha256, new.tailored_resume, new.proposal_fingerprint,
        new.idempotency_key, new.created_at
    ) is distinct from row(
        old.user_id, old.job_id, old.source, old.source_job_url, old.job_title, old.company,
        old.recipient_email, old.recipient_name, old.recipient_source, old.subject, old.body,
        old.resume_ref, old.resume_sha256, old.tailored_resume, old.proposal_fingerprint,
        old.idempotency_key, old.created_at
    ) then
        raise exception using errcode = '42501', message = 'application proposal snapshot is immutable';
    end if;
    return new;
end;
$$;

drop trigger if exists applications_snapshot_immutable on public.applications;
create trigger applications_snapshot_immutable
before update on public.applications
for each row execute function public.prevent_application_snapshot_mutation();

create or replace function public.prevent_application_event_mutation()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
begin
    raise exception using errcode = '42501', message = 'application events are append-only';
end;
$$;

drop trigger if exists application_events_append_only on public.application_events;
create trigger application_events_append_only
before update or delete on public.application_events
for each row execute function public.prevent_application_event_mutation();

create or replace function public.ensure_application_event_owner()
returns trigger
language plpgsql
set search_path = pg_catalog, public
as $$
declare
    application_user_id uuid;
begin
    select user_id into application_user_id
    from public.applications
    where id = new.application_id;
    if application_user_id is null or new.user_id is distinct from application_user_id then
        raise exception using errcode = '42501', message = 'application event owner mismatch';
    end if;
    return new;
end;
$$;

drop trigger if exists application_events_owner_consistent on public.application_events;
create trigger application_events_owner_consistent
before insert on public.application_events
for each row execute function public.ensure_application_event_owner();

create or replace function public.local_current_user_id()
returns uuid
language plpgsql
stable
set search_path = pg_catalog, public
as $$
declare
    configured_user text := current_setting('app.current_user_id', true);
    current_user_id uuid;
begin
    if configured_user is null or configured_user = '' then
        raise exception using errcode = '42501', message = 'application user is not set';
    end if;
    begin
        current_user_id := configured_user::uuid;
    exception when invalid_text_representation then
        raise exception using errcode = '22P02', message = 'application user is invalid';
    end;
    if not exists (select 1 from public.app_users where id = current_user_id) then
        raise exception using errcode = '42501', message = 'application user is unknown';
    end if;
    return current_user_id;
end;
$$;

create or replace function public.prepare_application(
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
set search_path = pg_catalog, public
as $$
declare
    current_user_id uuid := public.local_current_user_id();
    application_row public.applications;
begin
    insert into public.applications (
        user_id, job_id, source, source_job_url, job_title, company,
        recipient_email, recipient_name, recipient_source, subject, body,
        resume_ref, resume_sha256, tailored_resume, proposal_fingerprint,
        idempotency_key
    ) values (
        current_user_id, p_job_id, p_source, p_source_job_url, p_job_title, p_company,
        lower(p_recipient_email), p_recipient_name, p_recipient_source, p_subject, p_body,
        p_resume_ref, p_resume_sha256, p_tailored_resume, p_proposal_fingerprint,
        p_idempotency_key
    )
    on conflict (user_id, idempotency_key) do nothing
    returning * into application_row;

    if application_row.id is null then
        select * into application_row
        from public.applications
        where user_id = current_user_id and idempotency_key = p_idempotency_key
        for update;
        if application_row.proposal_fingerprint <> p_proposal_fingerprint then
            raise exception using errcode = '23505', message = 'idempotency key already used for a different proposal';
        end if;
    else
        insert into public.application_events (application_id, user_id, event_type, to_status, idempotency_key)
        values (application_row.id, current_user_id, 'prepared', application_row.status, p_idempotency_key);
    end if;
    return application_row;
end;
$$;

create or replace function public.approve_application(p_application_id uuid)
returns public.applications
language plpgsql
set search_path = pg_catalog, public
as $$
declare
    current_user_id uuid := public.local_current_user_id();
    application_row public.applications;
begin
    select * into application_row from public.applications
    where id = p_application_id and user_id = current_user_id for update;
    if application_row.id is null then raise exception using errcode = '22023', message = 'application not found'; end if;
    if application_row.status = 'approved' then return application_row; end if;
    if application_row.status not in ('ready_for_review', 'failed') then
        raise exception using errcode = '55000', message = 'application cannot be approved in its current state';
    end if;
    update public.applications set status = 'approved', approved_at = now(), failed_at = null, last_error_code = null
    where id = application_row.id;
    insert into public.application_events (application_id, user_id, event_type, from_status, to_status)
    values (application_row.id, current_user_id, 'approved', application_row.status, 'approved');
    select * into application_row from public.applications where id = p_application_id;
    return application_row;
end;
$$;

create or replace function public.cancel_application(p_application_id uuid)
returns public.applications
language plpgsql
set search_path = pg_catalog, public
as $$
declare
    current_user_id uuid := public.local_current_user_id();
    application_row public.applications;
begin
    select * into application_row from public.applications
    where id = p_application_id and user_id = current_user_id for update;
    if application_row.id is null then raise exception using errcode = '22023', message = 'application not found'; end if;
    if application_row.status = 'cancelled' then return application_row; end if;
    if application_row.status = 'sent' then
        raise exception using errcode = '55000', message = 'sent applications cannot be cancelled';
    end if;
    update public.applications set status = 'cancelled' where id = application_row.id;
    insert into public.application_events (application_id, user_id, event_type, from_status, to_status)
    values (application_row.id, current_user_id, 'cancelled', application_row.status, 'cancelled');
    select * into application_row from public.applications where id = p_application_id;
    return application_row;
end;
$$;

create or replace function public.send_application_dry_run(
    p_application_id uuid,
    p_expected_proposal_fingerprint text
)
returns public.applications
language plpgsql
set search_path = pg_catalog, public
as $$
declare
    current_user_id uuid := public.local_current_user_id();
    application_row public.applications;
begin
    select * into application_row from public.applications
    where id = p_application_id and user_id = current_user_id for update;
    if application_row.id is null then raise exception using errcode = '22023', message = 'application not found'; end if;
    if application_row.proposal_fingerprint <> p_expected_proposal_fingerprint then
        raise exception using errcode = '40001', message = 'proposal fingerprint is stale';
    end if;
    if application_row.status = 'sent' and application_row.dry_run then return application_row; end if;
    if application_row.status <> 'approved' then
        raise exception using errcode = '55000', message = 'only approved applications can be sent';
    end if;
    update public.applications set status = 'sent', dry_run = true, sent_at = now() where id = application_row.id;
    insert into public.application_events (application_id, user_id, event_type, from_status, to_status, metadata)
    values (application_row.id, current_user_id, 'dry_run_sent', application_row.status, 'sent', '{"dry_run": true}'::jsonb);
    select * into application_row from public.applications where id = p_application_id;
    return application_row;
end;
$$;

comment on table public.app_users is 'Local PostgreSQL application identity table; replace with an approved auth provider before production.';
comment on table public.candidate_profiles is 'One local candidate profile per app_users row.';
comment on table public.applications is 'Immutable application proposal snapshots; real email delivery is disabled.';
comment on table public.application_events is 'Append-only application lifecycle audit events.';

commit;
