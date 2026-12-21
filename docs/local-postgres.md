# Local PostgreSQL development

TalentGraph can run a local PostgreSQL 16 database with pgvector. This path is
separate from the existing Supabase migration and is intended for development.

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

## CI verification

GitHub Actions runs a separate PostgreSQL smoke-test job using the
`pgvector/pgvector:pg16` service image. The job creates a clean database,
applies the native migration, verifies the `vector` extension and core tables,
and runs the PostgreSQL adapter and persistence tests. It uses CI-only
`DATABASE_URL` and `JWT_SECRET` values and does not require Supabase secrets.
The job also executes a real `PostgresClient` table query and `match_jobs` call
against the freshly migrated service.

The existing offline unit job and manually triggered live integration job remain
separate. The live integration job still uses its explicitly configured
Supabase/Ollama secrets until that evaluation path is migrated independently.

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
