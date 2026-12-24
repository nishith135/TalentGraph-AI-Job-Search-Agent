# TalentGraph 🎯
### Find roles, tailor your resume, and prepare applications locally

---

Job hunting is broken. You spend more time reformatting your resume for each role than actually preparing for interviews. You manually read through dozens of job descriptions trying to figure out which ones are worth applying to. You rewrite your summary for every company. You copy-paste the same details into a hundred different application forms.

TalentGraph is built to fix that.

The free local release: describe the role you want, upload your resume once,
review matching live job postings, and get a per-role tailored summary/bullet
draft plus a reviewable recruiter-email handoff. TalentGraph never claims to
have sent an application, and it does not require a paid model or mail provider.

---

## What's the actual novelty here?

Most "resume matchers" are keyword filters with a UI. You paste a job description, they highlight words that match your resume, you do the rest yourself.

TalentGraph is an agent system. It doesn't just tell you what's missing — it acts on it.

The full vision is a pipeline that runs end to end without you touching it:

```
You describe what you want
        ↓
TalentGraph finds live matching jobs from real APIs
        ↓
It reads each job description and your resume together
        ↓
It rewrites your resume summary and bullets to match that specific role
        ↓
It submits the application
        ↓
You get a report of what was applied to and why
```

No generic resume blasted at 50 companies. A tailored application for each role, generated and submitted in minutes.

---

## Where it stands today

The local product path is built. It uses local PostgreSQL with pgvector, local
JWT authentication, and a static dashboard. Ollama is the default model provider;
the agent contract also supports other configured providers.

**What's working right now:** A user uploads a bounded PDF resume, queries in
plain English, gets semantically relevant jobs and skill gaps, reviews tailored
output per role, and can approve a proposal before opening a local email draft.

```
$ python -m agents.cli "find me junior Python developer roles in Bangalore with Django"

#1 — Python Developer at infomaticscorp
     Match score   : 0.655
     You have      : ['flask', 'python', 'rest api', 'sql']
     You're missing: ['django', 'postgresql']

SKILL GAP SUMMARY
  django       ██ (2/2 jobs)
  postgresql   ██ (2/2 jobs)

RECOMMENDATION: Focus on django, postgresql
```

**Intentionally not in the free release:** automatic email delivery, browser form
submission, recruiter discovery outside contact information exposed by a posting,
and a formatted DOCX/PDF resume export. These need additional provider cost,
consent, or product work.

---

## System architecture

### Layer 1 — Data pipeline

Runs on demand and on the scheduled daily GitHub Actions workflow. It fetches live job postings from real APIs, normalizes them into a clean schema, extracts skills and seniority using ML models, embeds each posting as a semantic vector, and stores everything in local PostgreSQL with pgvector.

```
Job APIs (Adzuna + more coming)
    ↓
Normalize + Deduplicate
    ↓
Extract skills    → regex + 100+ skill taxonomy
Extract seniority → zero-shot classification (bart-large-mnli)
    ↓
Embed → sentence-transformers (all-MiniLM-L6-v2)
    ↓
Store in pgvector
```

### Layer 2 — Agent graph (multi-agent orchestration with LangGraph)

```
"find me junior Python roles in Bangalore with Django"
                    ↓
        [ Intake Agent ]
        Parses query → structured filters
        seniority: junior | location: Bangalore | skills: [python, django]
                    ↓
        [ Retrieval Agent ]
        Embeds query → pgvector similarity search
        Applies metadata filters → top matching jobs
                    ↓
        [ Analysis Agent ]
        Loads resume PDF → computes skill intersection + gaps per job
                    ↓
        [ Critique Agent ]
        Quality check — too few results or low scores → loosen filters → retry
                    ↑___________________________|
                    ↓ (passed)
        [ Resume Tailoring Agent ]
        Rewrites resume summary + bullets per matched role (top 3)
        Strict anti-hallucination: reframes existing resume content only
                    ↓
        [ Response Agent ]
        Gap report with frequency ranking and tailored output
                    ↓
        [ Reviewable application proposal ]
        Owner-scoped draft with recipient and original posting link
                    ↓
        [ Manual email handoff ]
        Opens the user's local mail app only after approval
```

The critique loop is what makes the current system a proper multi-agent setup — not just a chain of functions. It self-corrects before showing results. The same principle applies to the application layer: no application gets submitted without passing a quality gate first.

---

## Tech stack

```
Python                   — core language
LangGraph                — multi-agent state machine orchestration
pgvector                 — vector similarity search inside Postgres
sentence-transformers    — semantic embeddings (all-MiniLM-L6-v2)
facebook/bart-large-mnli — zero-shot seniority classification
PostgreSQL + pgvector    — local database and vector store
Pydantic                 — schema validation on every agent output
pdfplumber               — resume PDF text extraction
Ollama (qwen2:7b)        — local LLM for query parsing and tailoring
FastAPI & Uvicorn        — backend API server with CORS for UI integration
Adzuna API               — live job postings (more sources coming)
Playwright               — deferred browser automation (not enabled)
```

---

## Quickstart

```bash
git clone https://github.com/nishith135/talentgraph
cd talentgraph
pip install -r requirements.txt
```

`.env` file (local development):
```
ADZUNA_APP_ID=your_id
ADZUNA_APP_KEY=your_key
DATABASE_URL=postgresql://talentgraph:talentgraph_dev@localhost:55432/talentgraph
POSTGRES_PORT=55432
POSTGRES_PASSWORD=talentgraph_dev
JWT_SECRET=replace-with-a-random-secret-at-least-32-characters
TALENTGRAPH_RESUME_DIR=data/resumes
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2:7b
```

Start PostgreSQL and apply the schema:

```powershell
docker compose up -d postgres
Get-Content database/migrations/001_wave3_local_postgres.sql |
  docker compose exec -T postgres psql -U talentgraph -d talentgraph -v ON_ERROR_STOP=1
```

Create a local account and token, then start the API and dashboard:

```powershell
python -m scripts.create_local_user --email you@example.com --display-name "Local User" --password "use-a-local-password"
python -m scripts.issue_local_token --email you@example.com --password "use-a-local-password"
python -m uvicorn api.main:app --reload
python -m http.server 4173 --directory dashboard
```

Open `http://127.0.0.1:4173`, save the token in Settings, upload a PDF, and run
a search. See [`docs/local-postgres.md`](docs/local-postgres.md) for database,
reset, and CI details.

The agent model contract is `LLM_PROVIDER` plus the selected provider's model
variable. It defaults to the local Ollama model `qwen2:7b`, so no paid service
is required. Set `LLM_PROVIDER=ollama` and `OLLAMA_MODEL` for another local
model, or use `LLM_PROVIDER=google` with `GOOGLE_API_KEY` and `GOOGLE_MODEL`
for Gemini. The selected provider variable takes precedence; `LLM_MODEL` is a
legacy fallback when it is unset.

```bash
# Fetch and process jobs
python -m pipeline

# Run a query from CLI
python -m agents.cli "find me junior Python developer roles in Bangalore with Django"

# Use your own resume
python -m agents.cli "find me Python roles in Bangalore" myresume.pdf

# Run the eval harness
python -m eval.harness

# Start FastAPI backend server
uvicorn api.main:app --reload
```

---

## Eval harness

Every change is tested against a 13-case golden dataset before it's trusted. The harness measures filter accuracy, retrieval count, gap detection, retry behavior, and resume tailoring purity (asserting zero hallucinated or absent skills).

```
Test cases : 13/13 passed
Checks     : 81/81 passed
Score      : 100%
```

The same eval infrastructure will gate the application layer — no resume gets auto-submitted without passing quality checks first.

---

## Status

### ✅ Built

- Ingestion pipeline — fetch, normalize, deduplicate, Pydantic validation
- Scheduled daily ingestion — GitHub Actions cron workflow (`.github/workflows/ingest.yml`)
- ML extraction — zero-shot seniority, regex skill matching (100+ taxonomy)
- pgvector semantic embeddings + hybrid retrieval
- PDF resume parsing — skills extracted from SKILLS section only (no false positives)
- Resume-to-JD semantic matching
- Skill gap analysis — per job and aggregate with frequency ranking
- 6-agent LangGraph graph with self-correcting critique retry loop and tailoring
- **Resume Tailoring Agent** — local Ollama `qwen2:7b` with strict anti-hallucination sanitization ensuring missing skills are reported as gaps and never written into the resume
- **FastAPI backend API** — `GET /health` and `POST /run` (multipart query + bounded PDF resume) with CORS enabled for local UI consumption
- **Local PostgreSQL deployment** — pgvector schema, multi-user JWT ownership, idempotent application persistence, and migration/smoke checks
- **Static dashboard** — settings, job search, gaps, tailored review, proposal approval, and manual email handoff
- CLI entry point
- Eval harness — 13-case golden dataset with schema, retrieval, gap, retry, critique, and tailoring-purity assertions
- Langfuse observability with tracing spans across all agents
- GitHub Actions CI eval gate

### Remaining work

- **Formatted resume export** — downloadable DOCX/PDF from the structured tailored draft
- **Recruiter enrichment** — sourced contacts beyond emails explicitly exposed by postings
- **Operational deployment** — HTTPS, secret management, rate limiting, backups, and monitoring
- **Optional automation** — paid mail delivery or browser submission after consent and further validation
- **Multi-source ingestion and richer tracking** — after the local Adzuna flow has real usage data

---

## Project structure

```
talentgraph/
  api/                 ← FastAPI backend (GET /health, POST /run)
  pipeline.py          ← ingestion entry point
  ingestion/           ← API fetch, normalize, database
  extraction/          ← skill taxonomy, extractor, Pydantic schemas
  retrieval/           ← embeddings, search, resume match, gap analysis
  agents/              ← LangGraph state, agents (intake, retrieval, analysis, critique, tailoring, response), CLI
  eval/                ← golden dataset, harness
  data/                ← resume PDF (gitignored)
  .github/workflows/   ← CI eval and daily ingestion workflows
```

---

*Built by Nishith Kashimalla while job hunting — [@nishithkashimalla](https://substack.com/@nishithkashimalla) on Substack.*
