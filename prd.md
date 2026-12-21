# TalentGraph — PRD

## What it is
A multi-agent job-application assistant. The user describes the role they want. TalentGraph finds live matching jobs, compares them to the user's resume, **tailors the resume per job**, and (stretch) submits applications. The gap analysis is only the intelligence layer; the tailoring and applying are the actual product.

Primary user: the author, job hunting for Python / backend / data / AI roles, mainly in Hyderabad.

## Current state (done, do not rebuild; current status below)

The implementation now includes the tailoring node, daily ingestion workflow, 13-case/55-check eval coverage, and the FastAPI wrapper. The historical baseline bullets below are retained for context; the roadmap and contract decisions above govern new work.
- **Current graph status:** The implemented graph is Intake → Retrieval → Analysis → Critique → Tailoring → Response; the older agent sequence in the historical bullet below is superseded.
- **Ingestion:** Adzuna API, normalize, dedupe, Pydantic validation, Supabase Postgres. Entry: `python -m pipeline`.
- **Extraction:** zero-shot seniority (bart-large-mnli), regex skill matching over a taxonomy in `extraction/skill_list.py`.
- **Retrieval:** pgvector embeddings (all-MiniLM-L6-v2), `match_jobs` SQL function, hybrid search, PDF resume parsing, gap analysis.
- **Agents (LangGraph):** Intake (Ollama qwen2:7b) → Retrieval → Analysis → Critique (retry loop, max 2) → Response. Entry: `python -m agents.cli "<query>" [resume.pdf]`.
- **Eval:** `eval/golden_dataset.py` (13 cases) + `eval/harness.py`, including tailoring-purity checks. The documented baseline is **13/13, 55/55 checks**; rerun locally before treating it as a release gate.
- **Observability:** Langfuse tracing via `agents/tracer.py`, one trace per run, one span per agent.
- **CI:** `.github/workflows/eval.yml` runs the eval harness on every push to main. Currently green.
- **Fresh job data:** `.github/workflows/ingest.yml` runs `python -m pipeline` on a daily schedule.
- **Resume tailoring:** `agents/tailoring_agent.py` produces per-job summaries and bullets for the top matches, with sanitization that prevents absent skills from being added.
- **API:** `api/main.py` exposes `GET /health` and `POST /run` for graph execution, including multipart resume upload support.

## Current roadmap

The original implementation plan below is complete through the tailoring, scheduled-ingestion, eval, README, and FastAPI milestones. The remaining product work is:

1. **Application Agent:** Begin with an explicit, user-approved email-based application flow. Add dry-run/approval behavior before any send action; defer Playwright browser automation until the email path is reliable.
2. **Application tracking:** Persist submission channel, status, timestamps, match score, tailoring output, errors, and eventual outcome.
3. **Dashboard:** Build search, skill-gap, tailored-resume review, approval, and application-history views against the existing FastAPI contract.
4. **Multi-source ingestion:** Add RemoteOK and Jooble after the Adzuna normalization boundaries are stable.
5. **Production hardening:** Add authentication/ownership checks, upload/request limits, structured API errors, and operational monitoring before broad exposure.

## Open contract decisions before application work
- **Resolved for Wave 2.0:** the first application flow is email-only, reviewable, and dry-run by default. Browser handoff and Playwright automation are deferred.
- **Resolved for Wave 2.0:** proposal creation and sending are separate actions; sending requires explicit approval for the exact proposal and idempotency protection.
- **Resolved for Wave 3.0:** [`docs/wave-3-persistence-contract.md`](docs/wave-3-persistence-contract.md) defines the approved Supabase Auth ownership, application/event persistence, RLS, idempotency, retention, and migration gates. Live application still requires the documented smoke test and rollback rehearsal.
- The dashboard framework, authentication provider, and deployment target remain unspecified.

See [`docs/application-contract.md`](docs/application-contract.md) for the frozen Wave 2.0 contract and [`docs/wave-3-persistence-contract.md`](docs/wave-3-persistence-contract.md) for the approved Wave 3.0 persistence contract. Wave 3.1 implements the durable boundary; live Supabase deployment remains a separate operational step.

## Completed implementation plan (historical; do not execute)
1. **Resume Tailoring Agent.** New node after Analysis and Critique, before Response. Inputs: base resume text, a job's description, and that job's matched/missing skills. Output: a tailored summary and reordered/reworded bullets per job. Rule: only reframe what is already true on the resume. Never invent skills or experience. Store the result in state (e.g. `tailored_resumes`) and show it in the Response output.
2. **Fresh job data.** Add a scheduled GitHub Actions workflow (cron, daily) that runs `python -m pipeline` so the DB stays current. Retrieval keeps querying the pre-embedded DB; do not fetch and embed live on every query.
3. **Eval for the new agent.** Add 2–3 golden cases that check the tailoring output does not contain skills absent from the base resume. Harness must stay at full pass.
4. **README update.** Reflect the real state and the tailoring agent. Keep the built vs planned split.
4b. Minimal FastAPI wrapper (GET /health, POST /run) so a UI can call the graph.
5. **Stretch, only if everything above is done:** Application Agent (email-based apply first; Playwright only if time remains).

## Hard constraints
- `python -m eval.harness` must stay at **40/40** (plus any new cases). Run it after every change.
- Do not change pinned dependency versions in `requirements.txt`. There is a known LangChain / LangGraph / Langfuse version conflict. The tracer code uses the older Langfuse API (`tracer.span`); do not upgrade Langfuse.
- Intake Agent uses local Ollama (qwen2:7b). The Gemini free tier is rate-limited (20 requests/day), so do not route agents through it.
- `requirements.txt` must stay Linux-compatible (no `pywin32`, `pywinpty`, etc.) and UTF-8 without BOM.
- Never commit `.env` or the resume PDF.
- No new features, refactors, or frameworks beyond the list above.

## Known limitations (do not "fix" unless asked)
- Adzuna descriptions are truncated.
- Seniority classifier over-predicts "senior" on vague JDs.
- Skill taxonomy gaps (e.g. noise like `unity`, `monday`).
- Response Agent says "strong match" when zero jobs are found (cosmetic bug, fix only if trivial).
- Dataset is small (~41–47 jobs).

## Working agreement for the AI agent
1. Scan the codebase first. Report what exists, anything broken or inconsistent, and your plan for task 1. **Wait for approval before editing.**
2. Work on a branch, one task at a time, in the priority order above.
3. After each task: run the eval harness, show the output, then stop for review.
4. Keep changes minimal. If something isn't required by the task, skip it.

## Definition of done
- Tailoring agent produces a per-job tailored resume with no invented skills.
- Eval harness fully passing locally and in CI.
- Scheduled ingestion workflow running.
- README matches reality.
