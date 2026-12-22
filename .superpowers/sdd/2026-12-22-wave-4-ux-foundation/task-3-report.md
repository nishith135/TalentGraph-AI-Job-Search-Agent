# Wave 4.0 Task 3 report

Connected the dashboard search workflow to the real `POST /run` API while keeping the existing preview and application boundaries explicit.

## Changes

- Added `dashboard/api-client.js` with the `runSearch` and `toUserError` interfaces.
- Added bearer authentication, multipart resume upload, timeout/abort handling, and safe public messages for HTTP, network, and malformed responses.
- Updated `dashboard/app.js` to use the adapter while preserving duplicate-submit protection, query/retry state, URL selection state, and preview labeling until a live result succeeds.
- Loaded the adapter from `dashboard/index.html` before the app module.
- Extended `tests/test_dashboard_contract.py` for auth/upload, 401/422/500, network failure, abort, and empty-result behavior.

## Verification

- `pytest tests/test_dashboard_contract.py -q` — 13 passed
- `pytest -q` — 52 passed; 1 existing LangGraph deprecation warning
- `node --check dashboard/api-client.js` — passed
- `node --check dashboard/app.js` — passed
- `git diff --check` — passed
- HTTP smoke: `GET http://127.0.0.1:8765/dashboard/` — HTTP 200; adapter script present

## Concerns

- The dashboard still intentionally leaves Tailor, Review, and application preparation unwired for later tasks.
- The API base URL and token continue to use the existing browser-session-only settings behavior; the adapter does not persist or log credentials.
