# Wave 4.0 UX Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Taste Skill dashboard direction into a clear, real-data workspace that explains what TalentGraph is doing and what the user can do next.

**Architecture:** Keep the current static dashboard as the first production slice, but split its browser code into small view-model, workflow-state, and API-adapter modules. The dashboard consumes the existing `POST /run` contract, renders explicit loading, empty, error, and result states, and keeps the tailored-resume and application boundaries visible without pretending they are wired.

**Tech Stack:** Plain HTML, CSS, and browser JavaScript; FastAPI; existing LangGraph graph; PostgreSQL-backed application API; Python/pytest tests; Playwright when available for browser checks.

**Spec:** `docs/ux-principles.md`, `docs/dashboard-design-skills.md`, `prd.md`, and the Taste Skill prototype at `dashboard-demos/taste-skill/index.html`.

## Global Constraints

- Use Taste Skill as the visual direction for this task; use Impeccable for UX/accessibility review and Hallmark for the final audit.
- Keep labels above inputs, explain errors and disabled controls, preserve scroll/back position, show `Step N of M`, and keep the primary action stable.
- Preview data must be clearly labelled; never claim a fake search, saved result, prepared proposal, or sent application.
- Preserve server-side authentication, ownership checks, request validation, and dry-run application approval boundaries.
- Do not add a frontend framework or change pinned backend dependencies in this slice.

## Review Focus

- **No resume selected:** the search explains whether the API default resume is being used and never hides the choice.
- **Zero matches:** the empty state explains how to broaden the query and keeps the role brief editable.
- **Expired or missing token:** the error names the authentication fix without exposing response internals.
- **Slow or failed graph run:** the UI keeps the workflow stage visible, prevents duplicate submits, and offers a retry without losing the query.
- **Back navigation:** returning from a role detail or later tab restores the selected role, active view, and scroll position.

### Task 1: Freeze the browser view contract

**Files:**
- Create: `dashboard/view-model.js`
- Create: `dashboard/workflow-state.js`
- Test: `tests/test_dashboard_contract.py`
- Modify: `dashboard/app.js`

**Interfaces:**
- `normalizeRunResponse(payload) -> DashboardRun`
- `createWorkflowState() -> WorkflowState`
- `WorkflowState.transition(event) -> WorkflowState`

- [ ] Write tests for a valid `/run` response, missing optional arrays, zero matches, and malformed match rows. Assert that malformed data becomes a safe user-facing error state rather than a browser exception.
- [ ] Run `pytest tests/test_dashboard_contract.py -q` and verify the new tests fail before implementation.
- [ ] Implement the view model and workflow state with explicit `idle`, `loading`, `empty`, `ready`, and `error` states. Keep API data separate from DOM rendering.
- [ ] Update `dashboard/app.js` to consume the contract instead of directly mapping raw response objects inside event handlers.
- [ ] Run the focused test and then `pytest -q`.
- [ ] Commit: `feat: define dashboard workflow contract`.

### Task 2: Build the Taste-based run workflow

**Files:**
- Modify: `dashboard/index.html`
- Modify: `dashboard/styles.css`
- Modify: `dashboard/app.js`
- Test: `tests/test_dashboard_contract.py`

**Interfaces:**
- Consumes `WorkflowState` and `DashboardRun` from Task 1.
- Produces a visible five-stage rail: `Brief`, `Retrieve`, `Match`, `Tailor`, `Review`.

- [ ] Add a test that a submitted query enters `loading`, disables duplicate submission, preserves the query, and returns to `ready`, `empty`, or `error` based on the adapter result.
- [ ] Run the focused test and verify it fails before the UI implementation.
- [ ] Implement the stage rail, step copy, stable primary action, loading treatment, empty state with a query-broadening action, and actionable error copy.
- [ ] Keep the selected role and active view in URL parameters and restore them on `popstate`.
- [ ] Run `pytest -q`, the JavaScript syntax check, and a local HTTP smoke check for `/dashboard/`.
- [ ] Commit: `feat: expose talentgraph search workflow in dashboard`.

### Task 3: Connect real `/run` results

**Files:**
- Create: `dashboard/api-client.js`
- Modify: `dashboard/app.js`
- Modify: `dashboard/index.html`
- Test: `tests/test_dashboard_contract.py`

**Interfaces:**
- `runSearch({ apiBase, token, query, resume }) -> Promise<DashboardRun>`
- `toUserError(response) -> DashboardError`

- [ ] Write tests for `200`, `401`, `422`, `500`, network failure, and an empty `matches` array. Assert that only safe public messages reach the view.
- [ ] Run the focused tests and verify failure before implementation.
- [ ] Implement a small `fetch` adapter with bearer-token support, multipart resume upload, timeout/abort handling, and no token logging or persistence beyond the existing session-only behavior.
- [ ] Connect the adapter to the workflow UI and keep preview mode explicitly labelled until a live response replaces it.
- [ ] Run `pytest -q`, `node --check dashboard/app.js`, and the local HTTP smoke check.
- [ ] Commit: `feat: connect dashboard to run api`.

### Task 4: UX review and hardening

**Files:**
- Modify: `dashboard/index.html`
- Modify: `dashboard/styles.css`
- Modify: `dashboard/app.js`
- Create: `docs/superpowers/reviews/2026-12-22-wave-4-ux-foundation.md`

- [ ] Exercise keyboard selection, focus return, mobile layout, empty results, authentication failure, retry, and back navigation.
- [ ] Run Impeccable review/audit where the local browser helper is available; record unavailable browser checks instead of claiming them.
- [ ] Run Hallmark static audit on the final dashboard files and fix every failure.
- [ ] Run `pytest -q`, syntax checks, diff checks, and the local HTTP smoke check.
- [ ] Record resolved findings and remaining limitations in the review document.
- [ ] Commit: `test: harden wave 4 dashboard workflow`.

## Handoff

This plan deliberately stops before wiring tailored-resume submission and application preparation. Those become Wave 4.1 and Wave 4.2 after the dashboard can reliably display a real run and preserve user context.
