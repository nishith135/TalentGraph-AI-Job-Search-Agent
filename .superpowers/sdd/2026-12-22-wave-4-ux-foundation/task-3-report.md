# Wave 4.0 Task 3 report

Connected the dashboard search workflow to the real `POST /run` API while keeping the existing preview and application boundaries explicit.

Corrective follow-up: user role/view navigation now creates history entries, while programmatic initial/result/error URL synchronization remains replacement-only. Each dashboard entry stores the selected role, active view, and scroll position; `popstate` reapplies the URL state and restores the saved scroll position without changing browser scroll-restoration policy.

## Changes

- Added `dashboard/api-client.js` with the `runSearch` and `toUserError` interfaces.
- Added bearer authentication, multipart resume upload, timeout/abort handling, and safe public messages for HTTP, network, and malformed responses.
- Updated `dashboard/app.js` to use the adapter while preserving duplicate-submit protection, query/retry state, URL selection state, and preview labeling until a live result succeeds.
- Updated dashboard history handling so user role/view changes use `pushState`, programmatic synchronization uses `replaceState`, and `popstate` restores saved role, view, and scroll state.
- Loaded the adapter from `dashboard/index.html` before the app module.
- Extended `tests/test_dashboard_contract.py` for auth/upload, 401/422/500, network failure, abort, empty-result behavior, and navigation history/scroll restoration.

## Verification

- `pytest tests/test_dashboard_contract.py -q` — 14 passed
- `pytest -q` — 53 passed; 1 existing LangGraph deprecation warning
- `node --check dashboard/api-client.js` — passed
- `node --check dashboard/app.js` — passed
- `git diff --check` — passed
- HTTP smoke: `GET http://127.0.0.1:8765/dashboard/` — HTTP 200; adapter script present

## Concerns

- The dashboard still intentionally leaves Tailor, Review, and application preparation unwired for later tasks.
- The API base URL and token continue to use the existing browser-session-only settings behavior; the adapter does not persist or log credentials.
