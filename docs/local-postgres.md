# Local PostgreSQL development

TalentGraph runs its free/local path on PostgreSQL 16 with pgvector. Supabase is
not required for the local application workflow.

## Start the database

Copy `.env.example` to `.env` and adjust the local values if needed. Then run:

```powershell
docker compose up -d postgres
docker compose ps
```

The default connection string is:

```text
postgresql://talentgraph:talentgraph_dev@localhost:55432/talentgraph
```

## Apply the native schema

With `psql` installed locally:

```powershell
$env:DATABASE_URL = "postgresql://talentgraph:talentgraph_dev@localhost:55432/talentgraph"
psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -f database/migrations/001_wave3_local_postgres.sql
```

Or run `psql` inside the container:

```powershell
Get-Content database/migrations/001_wave3_local_postgres.sql |
  docker compose exec -T postgres psql -U talentgraph -d talentgraph -v ON_ERROR_STOP=1
```

## Lifecycle function context

The local lifecycle functions derive ownership from a transaction-local setting,
not from a request body. A local caller must set it before calling a function:

```sql
select set_config('app.current_user_id', '<app_users.id>', true);
select * from public.approve_application('<application-id>');
```

The API now uses the local PostgreSQL repository and local JWT boundary by default.
Set `JWT_SECRET` to a random development-only value before issuing tokens. Do not
expose the default development password outside the local machine, and do not use
this compose configuration for production.

## Start the application

Create a local user and token after the database is running:

```powershell
python -m scripts.create_local_user --email you@example.com --display-name "Local User" --password "use-a-local-password"
python -m scripts.issue_local_token --email you@example.com --password "use-a-local-password"
```

Start the API and serve the static dashboard in separate terminals:

```powershell
python -m uvicorn api.main:app --reload
python -m http.server 4173 --directory dashboard
```

Open `http://127.0.0.1:4173`, paste the token into Settings, upload a PDF
resume, and run a search. Uploaded resumes are stored under
`TALENTGRAPH_RESUME_DIR` (default `data/resumes`) in a user-scoped directory,
addressed by a content hash, and never committed to Git.

## CI verification

GitHub Actions runs a separate PostgreSQL smoke-test job using the
`pgvector/pgvector:pg16` service image. The job creates a clean database,
applies the native migration, verifies the `vector` extension and core tables,
and runs the PostgreSQL adapter and persistence tests. It uses CI-only
`DATABASE_URL` and `JWT_SECRET` values and does not require Supabase secrets.
The job also executes a real `PostgresClient` table query and `match_jobs` call
against the freshly migrated service.

The existing offline unit job and manually triggered live integration job remain
separate. Live evaluation still needs the configured model and job data services;
the offline harness is the portable release gate for local models.

## Stop and reset

Stop while preserving data:

```powershell
docker compose stop postgres
```

Remove the local database volume only when you intentionally want a clean reset:

```powershell
docker compose down
docker volume rm talentgraph_talentgraph_postgres_data
```
