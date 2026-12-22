# Wave 4.0 UX hardening review

Date: 2026-12-22
Scope: dashboard workflow, response normalization, API connection policy, and accessibility contract.
Direction: Taste dashboard direction, with Impeccable UX/accessibility criteria and Hallmark static audit.

## Checks

- `pytest -q` — 59 passed; one existing LangGraph deprecation warning.
- `pytest -q tests/test_dashboard_contract.py` — 20 passed.
- `node --check dashboard/app.js` — passed.
- `node --check dashboard/api-client.js` — passed.
- `node --check dashboard/view-model.js` — passed.
- `node --check dashboard/workflow-state.js` — passed.
- `git diff --check` — passed.
- Hallmark `sloplint.mjs dashboard --genre modern-minimal --scope app --tier floor --render` — 0 FAIL, 0 REFLEX, 0 WARN across 4 files; render tier unavailable because `puppeteer-core` is not installed.
- Local HTTP smoke — `GET http://127.0.0.1:8765/dashboard/` returned HTTP 200 and included `api-client.js` and `view-model.js`.

## Findings and fixes

- Keyboard role selection re-rendered the table and could drop focus. Selection now restores focus to the selected row and exposes `aria-selected`, while the existing visible selected border/background remains in place.
- The disabled application-preparation action had explanatory copy nearby but no programmatic relationship. It now references the note with `aria-describedby`. Tailor, Review, and application preparation remain intentionally unwired.
- Closing Connection could leave focus in an unstable location after the dialog re-render path. The dialog now restores focus to its trigger on close.
- Scripted smooth scrolling could ignore reduced-motion intent. View navigation and the empty-state query shortcut now use an `auto` behavior when `prefers-reduced-motion: reduce` is active.
- Existing actionable states were retained: missing/expired authentication names the Connection fix, failed runs offer retry, empty results explain how to broaden the brief, and preview rows remain labelled as preview data.

## Corrective findings closed

- `/run` response normalization now treats an explicit non-success status, including `{status: "error"}`, as an error state. Each match must provide an ID and title; `{}` cannot become a fabricated ready row. Optional skill arrays remain tolerant when the row shape is otherwise valid. Focused coverage covers error status, malformed rows, and valid zero matches.
- Bearer credentials are sent only to the current page origin, `localhost`, or `127.0.0.1` over HTTP(S). Remote origins are rejected before `fetch`; the UI explains the safe local policy. A remote deployment may opt in only through trusted, non-user-editable `globalThis.TalentGraphConfig.allowedApiOrigins` origin entries supplied by the deployment, never through the connection field itself.
- Matches, Gaps, and Applications are section-navigation links, not tabs: they use real `href` targets and `aria-current="location"` while the primary navigation uses `aria-current="page"`. No `role="tab"`, `role="tabpanel"`, or `aria-controls` remain in the section-navigation contract. `aria-selected` is intentionally retained on interactive role rows for keyboard selection state; it is not used for tabs.
- The matches ledger no longer carries the orphaned `role="tabpanel"` or tab-specific `aria-labelledby`; the dashboard contract asserts both cannot return while section navigation remains link-based.

## Exercised behavior

The repository’s contract tests cover loading/duplicate-submit guards, empty results, safe authentication/API error messages, retry query preservation, URL navigation, and back-navigation scroll state. The final source review also checked keyboard row activation/focus return, visible selection, disabled-state explanation, reduced-motion handling, mobile overflow rules, label placement, and the explicit preview/unwired boundaries.

## Limitations

- Browser automation and rendered viewport checks were unavailable. The Impeccable launcher could not load because its engine was not installed and provisioning required unavailable network/write permissions; Hallmark's render tier also found no local `puppeteer-core`. No screenshot, mobile-browser, screen-reader, or live keyboard-browser result is claimed here.
- The HTTP smoke test validates static serving only; it does not execute the dashboard in a browser or call a live `/run` API.
- Tailor, Review, and application preparation are intentionally not wired in Wave 4.0; they remain Wave 4.1/4.2 work.
