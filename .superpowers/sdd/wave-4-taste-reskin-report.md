# Wave 4 Taste reskin report

## Status

Implemented the production dashboard visual correction from Hallmark Blueprint to the Taste editorial workbench direction. Runtime behavior, `/run` wiring, workflow state, navigation, URL state, preview labeling, and accessibility markup were preserved.

## Changed files

- `dashboard/app.js` — added a visible check mark only to the selected role row; the row keeps its `aria-selected` state and border cue.
- `dashboard/tokens.css` — replaced cyanotype tokens with warm paper, deep ink, rust signal, and editorial type tokens.
- `dashboard/styles.css` — restyled the existing workbench, query form, workflow rail, role ledger, detail panel, states, and dialog; removed Hallmark Blueprint comments and styled the selected-row check mark.
- `dashboard/index.html` — switched the font links to Newsreader and Source Sans 3.

## Checks

- `pytest -q` — 59 passed; 1 existing LangGraph deprecation warning.
- JavaScript syntax — passed for `app.js`, `api-client.js`, `view-model.js`, and `workflow-state.js`.
- `git diff --check` — passed.
- HTTP smoke — `GET http://127.0.0.1:8766/dashboard/` returned HTTP 200 and included `api-client.js` and `view-model.js`.
- Hallmark static audit — the actual static failure is the first-line stamp rule in `dashboard/base.css`; `dashboard/styles.css` intentionally has no Hallmark stamp because production CSS must not retain Hallmark visual-stamp comments, so it is not an audit failure.

## Corrective findings

- UX/accessibility: muted text was below 4.5:1 on the warm paper surfaces; `--color-muted` is now `#626660` (5.14:1 on paper and 4.57:1 on paper-2).
- UX/accessibility: selected role rows relied on color and border alone; selected rows now include a visible check mark while retaining `aria-selected` and the border cue.
- Hallmark static audit: `dashboard/base.css` still fails the stamp rule. This is a static-audit convention failure, separate from the UX/accessibility findings above.

## Concerns

- Hallmark render-tier checks were unavailable because `puppeteer-core` is not installed locally, globally, or via `HALLMARK_PUPPETEER`.
- The new typefaces load from Google Fonts with the existing system fallbacks; offline rendering will use the fallbacks.
