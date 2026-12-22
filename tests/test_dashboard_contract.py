"""Contract tests for the dashboard's DOM-free browser data modules."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def run_node(expression: str) -> Any:
    script = """
const fs = require('fs');
const vm = require('vm');
globalThis.sessionStorage = { getItem: () => null };
vm.runInThisContext(fs.readFileSync('dashboard/view-model.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/workflow-state.js', 'utf8'));
""" + expression
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def run_browser(expression: str) -> Any:
    script = r'''
const fs = require('fs');
const vm = require('vm');
const elements = new Map();
const listeners = {};
function element(name, value = '') {
  const classes = new Set();
  const item = {
    name, value, files: [], disabled: false, hidden: false, textContent: '', innerHTML: '', dataset: {}, listeners: {}, attributes: {},
    classList: { toggle: (name, enabled) => enabled ? classes.add(name) : classes.delete(name), contains: (name) => classes.has(name) },
    addEventListener(type, handler) { this.listeners[type] = handler; },
    setAttribute(name, value) { this.attributes[name] = String(value); },
    removeAttribute(name) { delete this.attributes[name]; },
    getAttribute(name) { return this.attributes[name] || null; },
    scrollIntoView() {}, focus() {}, querySelector() { return null; },
    requestSubmit() { this.lastSubmitPromise = this.listeners.submit({ preventDefault() {}, currentTarget: this }); return this.lastSubmitPromise; }
  };
  elements.set(name, item);
  return item;
}
const selectors = {
  '[data-query-form]': element('form'), '#query': element('query', 'Python backend roles in Hyderabad'), '#resume': element('resume'),
  '[data-run-button]': element('run-button'), '[data-form-status]': element('form-status'), '[data-role-rows]': element('role-rows'),
  '[data-result-count]': element('result-count'), '[data-table-loading]': element('table-loading'), '[data-table-empty]': element('table-empty'),
  '[data-table-error]': element('table-error'), '[data-table-error-message]': element('table-error-message'), '.table-wrap': element('table-wrap'),
  '[data-detail-content]': element('detail-content'), '[data-detail-id]': element('detail-id'), '[data-gap-list]': element('gap-list'),
  '[data-connection-state]': element('connection-state'), '[data-connection-label]': element('connection-label'),
  '[data-workflow-step]': element('workflow-step'), '[data-workflow-note]': element('workflow-note'), '[data-open-settings]': element('open-settings'),
  '[data-settings-dialog]': Object.assign(element('settings-dialog'), { showModal() {}, close() {} }), '[data-save-settings]': element('save-settings'),
  '#api-base': element('api-base'), '#api-token': element('api-token'), '[data-focus-query]': element('focus-query'), '[data-retry]': element('retry')
};
const views = ['matches', 'gaps', 'applications'].map((view) => { const item = element('view-' + view); item.dataset.view = view; return item; });
const primaryNav = ['matches', 'gaps', 'applications'].map((view) => { const item = element('nav-' + view); item.dataset.view = view; return item; });
const stages = ['brief', 'retrieve', 'match', 'tailor', 'review'].map((stage) => { const item = element('stage-' + stage); item.dataset.stage = stage; return item; });
const panels = new Map(['matches', 'gaps', 'applications'].map((id) => [id, { scrollIntoView() {} }]));
globalThis.sessionStorage = { getItem: () => null, setItem() {} };
globalThis.FormData = class { constructor() { this.values = {}; } append(name, value) { this.values[name] = value; } };
globalThis.document = {
  querySelector(selector) { return selectors[selector] || null; },
  querySelectorAll(selector) { if (selector === '[data-view]') return [...primaryNav, ...views]; if (selector === '.view-switch [data-view]') return views; if (selector === '.primary-nav [data-view]') return primaryNav; if (selector === '[data-stage]') return stages; return []; },
  getElementById(id) { return panels.get(id) || null; }
};
const location = { href: 'http://localhost/dashboard/?role=preview-02&view=gaps', get search() { return new URL(this.href).search; } };
globalThis.window = {
  location,
  history: { state: null, replaceState(_state, _title, url) { location.href = String(url); } },
  addEventListener(type, handler) { listeners[type] = handler; },
  scrollTo() {}
};
let responseIndex = 0;
const responses = [
  { ok: true, json: async () => ({ matches: [{ id: 'live-1', title: 'Live role', company: 'Live co', matched_skills: [], missing_skills: [] }] }) },
  { ok: false, status: 500 },
  { ok: true, json: async () => ({ matches: [] }) }
];
let fetchCount = 0;
let lastBody = null;
globalThis.fetch = async (_url, options) => { fetchCount += 1; lastBody = options.body; return responses[responseIndex++]; };
vm.runInThisContext(fs.readFileSync('dashboard/view-model.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/workflow-state.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/app.js', 'utf8'));
''' + "\n(async () => {\n" + expression + "\n})().catch((error) => { console.error(error); process.exitCode = 1; });"
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def test_normalizes_valid_run_response() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{job_id: 'job-1', title: 'Backend Engineer', matched_skills: ['Python'], missing_skills: ['Kubernetes']}]})))"
    )
    assert result["status"] == "ready"
    assert result["matches"][0]["id"] == "job-1"
    assert result["matches"][0]["evidence"] == [["Python", "present"]]


def test_normalizes_actual_run_response_skill_fields() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({status: 'success', matches: [{job_id: 'job-1', title: 'Backend Engineer', skills_matched: ['Python'], skills_missing: ['Kubernetes']}]})))"
    )
    assert result["matches"][0]["evidence"] == [["Python", "present"]]
    assert result["matches"][0]["gaps"] == [["Kubernetes", "role mention"]]


def test_missing_optional_arrays_are_empty() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{id: 'job-1', title: 'Role'}]})))"
    )
    assert result["status"] == "ready"
    assert result["matches"][0]["evidence"] == []
    assert result["matches"][0]["gaps"] == []


def test_zero_matches_is_an_empty_run() -> None:
    result = run_node("console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: []})))")
    assert result == {"status": "empty", "matches": [], "error": None}


def test_malformed_match_is_a_safe_error_state() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{id: 'job-1', matched_skills: 'Python'}]})))"
    )
    assert result["status"] == "error"
    assert result["matches"] == []
    assert result["error"] == "The API returned an invalid match result. Try the run again."


def test_workflow_transitions_keep_data_out_of_dom() -> None:
    result = run_node(
        "let state = TalentGraphWorkflow.createWorkflowState(); state = state.transition({type: 'submit', query: 'backend engineer'}); state = state.transition({type: 'resolve', run: {status: 'ready', matches: [{id: 'job-1'}], error: null}}); console.log(JSON.stringify({status: state.status, query: state.query, matches: state.run.matches.length}));"
    )
    assert result == {"status": "ready", "query": "backend engineer", "matches": 1}


def test_workflow_has_explicit_success_empty_and_error_transitions() -> None:
    result = run_node(
        "let state = TalentGraphWorkflow.createWorkflowState().transition({type: 'submit', query: 'backend engineer'}); let ready = state.transition({type: 'success', run: {status: 'ready', matches: [], error: null}}); let empty = state.transition({type: 'empty', run: {status: 'empty', matches: [], error: null}}); let error = state.transition({type: 'error', error: 'Request failed'}); console.log(JSON.stringify({loading: state.status, ready: ready.status, empty: empty.status, error: error.status}));"
    )
    assert result == {"loading": "loading", "ready": "ready", "empty": "empty", "error": "error"}


def test_submitted_query_enters_loading_and_resolves_without_losing_query() -> None:
    result = run_node(
        "let state = TalentGraphWorkflow.createWorkflowState(); state = state.transition({type: 'submit', query: 'platform engineer in Hyderabad'}); let ready = state.transition({type: 'success', run: {status: 'ready', matches: [{id: 'job-1'}], error: null}}); let empty = state.transition({type: 'empty', run: {status: 'empty', matches: [], error: null}}); let error = state.transition({type: 'error', error: 'Check the connection and try again.'}); console.log(JSON.stringify({loading: state.status, query: state.query, ready: [ready.status, ready.query], empty: [empty.status, empty.query], error: [error.status, error.query]}));"
    )
    assert result == {
        "loading": "loading",
        "query": "platform engineer in Hyderabad",
        "ready": ["ready", "platform engineer in Hyderabad"],
        "empty": ["empty", "platform engineer in Hyderabad"],
        "error": ["error", "platform engineer in Hyderabad"],
    }


def test_primary_navigation_declares_url_aware_views() -> None:
    html = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    assert 'href="#gaps" data-view="gaps"' in html
    assert 'href="#applications" data-view="applications"' in html


def test_dashboard_run_guards_loading_states_navigation_and_popstate() -> None:
    result = run_browser(r'''
const form = selectors['[data-query-form]'];
const submitEvent = { preventDefault() {}, currentTarget: form };
window.location.href = 'http://localhost/dashboard/?role=preview-03&view=gaps';
listeners.popstate();
const popstate = { url: new URL(window.location.href).search, detailHasAppliedRole: selectors['[data-detail-content]'].innerHTML.includes('Applied AI Engineer') };
const navAfterPopstate = { current: primaryNav.find((link) => link.classList.contains('is-current')).dataset.view, ariaCurrent: primaryNav.find((link) => link.getAttribute('aria-current') === 'page').dataset.view };
const firstRun = form.listeners.submit(submitEvent);
const loading = { queryDisabled: selectors['#query'].disabled, resumeDisabled: selectors['#resume'].disabled, buttonDisabled: selectors['[data-run-button]'].disabled, loadingVisible: !selectors['[data-table-loading]'].hidden };
form.listeners.submit(submitEvent);
const duplicateSubmitCount = fetchCount;
await firstRun;
const successUrl = new URL(window.location.href).search;
selectors['#query'].value = 'new brief';
const errorRun = form.listeners.submit(submitEvent);
await errorRun;
const errorState = { visible: !selectors['[data-table-error]'].hidden, tableHidden: selectors['.table-wrap'].hidden, query: selectors['#query'].value };
selectors['#query'].value = 'edited after failure';
selectors['[data-retry]'].listeners.click();
await form.lastSubmitPromise;
const emptyState = { visible: !selectors['[data-table-empty]'].hidden, errorHidden: selectors['[data-table-error]'].hidden, retryQuery: lastBody.values.query };
const emptyUrl = new URL(window.location.href).search;
views[2].listeners.click({ preventDefault() {} });
const applicationsUrl = new URL(window.location.href).search;
primaryNav[2].listeners.click({ preventDefault() {} });
const navAfterAnchor = { matchesCurrent: primaryNav[0].classList.contains('is-current'), gapsCurrent: primaryNav[1].classList.contains('is-current'), applicationsCurrent: primaryNav[2].classList.contains('is-current'), ariaCurrent: primaryNav.map((link) => link.attributes['aria-current'] || null) };
console.log(JSON.stringify({ loading, duplicateSubmitCount, successUrl, errorState, emptyState, emptyUrl, applicationsUrl, popstate, navAfterPopstate, navAfterAnchor }));
''')
    assert result["loading"] == {"queryDisabled": True, "resumeDisabled": True, "buttonDisabled": True, "loadingVisible": True}
    assert result["duplicateSubmitCount"] == 1
    assert "role=live-1" in result["successUrl"]
    assert result["errorState"] == {"visible": True, "tableHidden": True, "query": "new brief"}
    assert result["emptyState"] == {"visible": True, "errorHidden": True, "retryQuery": "new brief"}
    assert "role=" not in result["emptyUrl"]
    assert "view=applications" in result["applicationsUrl"]
    assert result["popstate"] == {"url": "?role=preview-03&view=gaps", "detailHasAppliedRole": True}
    assert result["navAfterPopstate"] == {"current": "gaps", "ariaCurrent": "gaps"}
    assert result["navAfterAnchor"] == {"matchesCurrent": False, "gapsCurrent": False, "applicationsCurrent": True, "ariaCurrent": [None, None, "page"]}
