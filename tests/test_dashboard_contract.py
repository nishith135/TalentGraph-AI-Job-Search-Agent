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
vm.runInThisContext(fs.readFileSync('dashboard/api-client.js', 'utf8'));
""" + expression
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def run_node_async(expression: str) -> Any:
    script = """
const fs = require('fs');
const vm = require('vm');
globalThis.sessionStorage = { getItem: () => null };
vm.runInThisContext(fs.readFileSync('dashboard/view-model.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/workflow-state.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/api-client.js', 'utf8'));
(async () => {
""" + expression + """
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""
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
  '[data-agent-activity]': element('agent-activity'), '[data-activity-status]': element('activity-status'), '[data-activity-list]': element('activity-list'),
  '[data-application-panel]': element('application-panel'), '[data-application-state]': element('application-state'), '[data-settings-status]': element('settings-status'),
  '[data-settings-dialog]': Object.assign(element('settings-dialog'), { showModal() {}, close() {} }), '[data-save-settings]': element('save-settings'),
  '#api-base': element('api-base'), '#api-token': element('api-token'), '#managed-resume-ref': element('managed-resume-ref'), '#managed-resume-sha256': element('managed-resume-sha256'), '[data-focus-query]': element('focus-query'), '[data-retry]': element('retry')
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
let replaceStateCount = 0;
let pushStateCount = 0;
globalThis.window = {
  location,
  history: {
    state: null,
    replaceState(state, _title, url) { replaceStateCount += 1; this.state = state; location.href = String(url); },
    pushState(state, _title, url) { pushStateCount += 1; this.state = state; location.href = String(url); }
  },
  addEventListener(type, handler) { listeners[type] = handler; },
  scrollY: 0,
  scrollTo({ top }) { this.scrollY = top; }
};
let responseIndex = 0;
const responses = [
  { ok: true, json: async () => ({ matches: [{ id: 'live-1', title: 'Live role', company: 'Live co', source: 'Job board', apply_email: 'jobs@live.example', matched_skills: [], missing_skills: [] }, { id: 'live-2', title: 'Second role', company: 'Second co', source: 'Job board', apply_email: 'jobs@second.example', matched_skills: [], missing_skills: [] }], tailored_resumes: [{ job_title: ' live role ', company: 'live co', tailored_summary: '<script>draft</script>', tailored_bullets: ['Built APIs'], skill_gaps: ['Kubernetes'] }] }) },
  { ok: false, status: 500 },
  { ok: true, json: async () => ({ matches: [] }) }
];
let fetchCount = 0;
let lastBody = null;
globalThis.fetch = async (_url, options) => { fetchCount += 1; lastBody = options.body; return responses[responseIndex++]; };
vm.runInThisContext(fs.readFileSync('dashboard/view-model.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/workflow-state.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('dashboard/api-client.js', 'utf8'));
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


def test_normalizes_tailoring_by_normalized_job_id_and_title_company() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{job_id: 'job-1', title: 'Backend Engineer', company: 'Acme'}], tailored_resumes: [{job_id: ' JOB 1 ', job_title: 'Different label', company: 'Other', tailored_summary: 'Targeted summary', tailored_bullets: ['Built APIs'], skill_gaps: []}]})))"
    )
    assert result["status"] == "ready"
    assert result["tailoredResumes"][0]["jobId"] == "job-1"


def test_rejects_ambiguous_legacy_tailoring_and_mismatched_identity() -> None:
    expression = """
const duplicateMatches = {matches: [
  {job_id: 'job-1', title: 'Backend Engineer', company: 'Acme'},
  {job_id: 'job-2', title: 'Backend Engineer', company: 'Acme'}
]};
const legacy = {job_title: 'Backend Engineer', company: 'Acme', tailored_summary: 'ok', tailored_bullets: ['x'], skill_gaps: []};
const mismatched = {...legacy, job_id: 'job-3'};
console.log(JSON.stringify({
  ambiguous: TalentGraphViewModel.normalizeRunResponse({...duplicateMatches, tailored_resumes: [legacy]}).status,
  mismatched: TalentGraphViewModel.normalizeRunResponse({matches: [duplicateMatches.matches[0]], tailored_resumes: [mismatched]}).status
}));
"""
    assert run_node(expression) == {"ambiguous": "error", "mismatched": "error"}


def test_malformed_mismatched_duplicate_and_empty_tailoring_are_safe_errors() -> None:
    cases = [
        {"tailored_summary": "ok", "tailored_bullets": [], "skill_gaps": []},
        {"job_title": "Other", "company": "Acme", "tailored_summary": "ok", "tailored_bullets": ["x"], "skill_gaps": []},
        {"job_title": "Backend Engineer", "company": "Acme", "tailored_summary": "ok", "tailored_bullets": ["x"], "skill_gaps": []},
    ]
    expression = "const base = {matches: [{job_id: 'job-1', title: 'Backend Engineer', company: 'Acme'}]}; const cases = " + json.dumps(cases) + "; const results = cases.map((item) => TalentGraphViewModel.normalizeRunResponse({...base, tailored_resumes: [item]}).status); const duplicate = TalentGraphViewModel.normalizeRunResponse({...base, tailored_resumes: [cases[2], cases[2]]}).status; console.log(JSON.stringify({results, duplicate}));"
    result = run_node(expression)
    assert result == {"results": ["error", "error", "ready"], "duplicate": "error"}


def test_xss_strings_remain_text_in_tailored_normalization() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{id: 'job-1', title: '<b>Role</b>', company: 'Acme'}], tailored_resumes: [{job_title: '<b>Role</b>', company: 'Acme', tailored_summary: '<script>alert(1)</script>', tailored_bullets: ['<img src=x>'], skill_gaps: ['<i>Gap</i>']}]})))"
    )
    assert result["tailoredResumes"][0]["summary"] == "<script>alert(1)</script>"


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
    assert result == {"status": "empty", "matches": [], "tailoredResumes": [], "error": None}


def test_error_status_is_a_safe_error_state() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({status: 'error', matches: []})))"
    )
    assert result["status"] == "error"
    assert result["matches"] == []
    assert result["error"] == "The API returned an invalid match result. Try the run again."


def test_error_status_preserves_only_a_valid_api_stage() -> None:
    result = run_node(
        "console.log(JSON.stringify({generic: TalentGraphViewModel.normalizeRunResponse({status: 'error'}), staged: TalentGraphViewModel.normalizeRunResponse({status: 'error', stage: 'match'}), invalid: TalentGraphViewModel.normalizeRunResponse({status: 'error', stage: 'database'})}))"
    )
    assert result["generic"]["stage"] is None
    assert result["staged"]["stage"] == "match"
    assert result["invalid"]["stage"] is None


def test_empty_match_row_is_not_fabricated_into_ready_data() -> None:
    result = run_node("console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({status: 'success', matches: [{}]})))")
    assert result["status"] == "error"
    assert result["matches"] == []


def test_valid_zero_matches_with_success_status_is_empty() -> None:
    result = run_node("console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({status: 'success', matches: []})))")
    assert result == {"status": "empty", "matches": [], "tailoredResumes": [], "error": None}


def test_malformed_match_is_a_safe_error_state() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{id: 'job-1', matched_skills: 'Python'}]})))"
    )
    assert result["status"] == "error"
    assert result["matches"] == []
    assert result["error"] == "The API returned an invalid match result. Try the run again."


def test_api_client_sends_bearer_token_and_multipart_resume() -> None:
    result = run_node_async(
        """
globalThis.FormData = class { constructor() { this.values = {}; } append(name, value) { this.values[name] = value; } };
let request;
globalThis.fetch = async (_url, options) => { request = options; return { ok: true, json: async () => ({ matches: [{ id: 'live-1', title: 'Live role' }] }) }; };
const resume = { name: 'resume.pdf' };
const run = await TalentGraphApi.runSearch({ apiBase: 'http://localhost:8000/', token: 'secret-token', query: 'backend engineer', resume });
console.log(JSON.stringify({ status: run.status, auth: request.headers.Authorization, query: request.body.values.query, resume: request.body.values.resume.name }));
"""
    )
    assert result == {"status": "ready", "auth": "Bearer secret-token", "query": "backend engineer", "resume": "resume.pdf"}


def test_api_origin_policy_allows_local_and_same_origin_but_rejects_arbitrary_remote() -> None:
    result = run_node(
        "console.log(JSON.stringify({local: TalentGraphApi.isAllowedApiOrigin('http://127.0.0.1:8000', 'https://app.example.test'), same: TalentGraphApi.isAllowedApiOrigin('https://app.example.test/api', 'https://app.example.test'), remote: TalentGraphApi.isAllowedApiOrigin('https://evil.example.test', 'https://app.example.test')}))"
    )
    assert result == {"local": True, "same": True, "remote": False}


def test_api_client_does_not_send_token_to_arbitrary_remote_origin() -> None:
    result = run_node_async(
        """
let fetchCalled = false;
globalThis.fetch = async () => { fetchCalled = true; return { ok: true, json: async () => ({ status: 'success', matches: [] }) }; };
try { await TalentGraphApi.runSearch({ apiBase: 'https://evil.example.test', token: 'secret-token', query: 'backend engineer' }); }
catch (error) { console.log(JSON.stringify({ code: error.code, message: error.message, fetchCalled })); }
"""
    )
    assert result == {
        "code": "unsafe_origin",
        "message": "Connection blocked: use the same dashboard origin or a localhost/127.0.0.1 API. Remote origins require a trusted deployment allowlist; the token was not sent.",
        "fetchCalled": False,
    }


def test_api_client_maps_http_network_and_abort_errors_to_safe_messages() -> None:
    result = run_node_async(
        """
const messages = {};
for (const [label, failure] of Object.entries({
  unauthorized: { ok: false, status: 401 },
  invalid: { ok: false, status: 422 },
  server: { ok: false, status: 500 },
  network: new TypeError('socket details must stay private'),
  timeout: Object.assign(new Error('abort details must stay private'), { name: 'AbortError' })
})) {
  globalThis.fetch = async () => { if (failure instanceof Error) throw failure; return failure; };
  try { await TalentGraphApi.runSearch({ apiBase: 'http://localhost:8000', query: 'backend engineer' }); }
  catch (error) { messages[label] = { name: error.name, code: error.code, message: error.message }; }
}
console.log(JSON.stringify(messages));
"""
    )
    assert result == {
        "unauthorized": {"name": "DashboardError", "code": "http_401", "message": "Authentication is required. Add a local access token in Connection."},
        "invalid": {"name": "DashboardError", "code": "http_422", "message": "The role brief or resume could not be validated. Check the inputs and try again."},
        "server": {"name": "DashboardError", "code": "http_500", "message": "The job search could not be completed. Try again."},
        "network": {"name": "DashboardError", "code": "network", "message": "Could not reach the TalentGraph API. Check the connection and try again."},
        "timeout": {"name": "DashboardError", "code": "timeout", "message": "The run took too long. Try again with a narrower role brief."},
    }


def test_api_client_preserves_empty_run_contract() -> None:
    result = run_node_async(
        """
globalThis.fetch = async () => ({ ok: true, json: async () => ({ matches: [] }) });
console.log(JSON.stringify(await TalentGraphApi.runSearch({ apiBase: 'http://localhost:8000', query: 'niche role' })));
"""
    )
    assert result == {"status": "empty", "matches": [], "tailoredResumes": [], "error": None}


def test_run_preserves_managed_resume_identity_for_application_review() -> None:
    result = run_node(
        "console.log(JSON.stringify(TalentGraphViewModel.normalizeRunResponse({matches: [{job_id: 'job-1', title: 'Role'}], resume_ref: 'managed://user/hash.pdf', resume_sha256: 'a'.repeat(64)})))"
    )
    assert result["resumeRef"] == "managed://user/hash.pdf"
    assert result["resumeSha256"] == "a" * 64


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


def test_agent_activity_reports_lifecycle_without_inventing_metrics() -> None:
    result = run_node(
        "const idle = TalentGraphWorkflow.createWorkflowState(); const loading = idle.transition({type: 'submit', query: 'backend engineer'}); const ready = loading.transition({type: 'success', run: {status: 'ready', matches: [{id: 'job-1'}], error: null}}); console.log(JSON.stringify({idle: TalentGraphWorkflow.getActivityStages(idle, {mode: 'preview'}).map((stage) => stage.status), loading: TalentGraphWorkflow.getActivityStages(loading, {mode: 'preview'}).map((stage) => stage.status), ready: TalentGraphWorkflow.getActivityStages(ready, {mode: 'live', matches: [{id: 'job-1'}], tailoredResumes: [{jobId: 'job-1'}]}).map((stage) => stage.status)}));"
    )
    assert result == {
        "idle": ["idle", "idle", "idle", "idle", "idle"],
        "loading": ["complete", "loading", "idle", "idle", "idle"],
        "ready": ["complete", "complete", "complete", "complete", "complete"],
    }


def test_agent_activity_exposes_live_panel_and_native_overscroll_contract() -> None:
    html = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    styles = (ROOT / "dashboard" / "styles.css").read_text(encoding="utf-8")
    app = (ROOT / "dashboard" / "app.js").read_text(encoding="utf-8")
    assert 'data-agent-activity' in html
    assert 'data-activity-list' in html
    assert 'getActivityStages' in app
    assert 'overscroll-behavior-x: contain' in styles
    assert 'animation: loading-sweep' in styles
    assert 'prefers-reduced-motion: reduce' in styles


def test_agent_activity_dom_reflects_loading_and_error_states() -> None:
    result = run_browser(r'''
const form = selectors['[data-query-form]'];
const submitEvent = { preventDefault() {}, currentTarget: form };
const firstRun = form.listeners.submit(submitEvent);
const loading = { status: selectors['[data-activity-status]'].textContent, html: selectors['[data-activity-list]'].innerHTML };
await firstRun;
const errorRun = form.listeners.submit(submitEvent);
await errorRun;
const error = { status: selectors['[data-activity-status]'].textContent, html: selectors['[data-activity-list]'].innerHTML };
console.log(JSON.stringify({ loading: { status: loading.status, hasLoading: loading.html.includes('activity-stage--loading') }, error: { status: error.status, hasError: error.html.includes('activity-stage--error') } }));
''')
    assert result == {
        "loading": {"status": "Live run in progress", "hasLoading": True},
        "error": {"status": "Run stopped", "hasError": False},
    }


def test_failed_run_without_stage_keeps_rail_run_level() -> None:
    result = run_browser(r'''
const form = selectors['[data-query-form]'];
const submitEvent = { preventDefault() {}, currentTarget: form };
await form.listeners.submit(submitEvent);
await form.listeners.submit(submitEvent);
console.log(JSON.stringify({
  step: selectors['[data-workflow-step]'].textContent,
  currentStage: stages.find((item) => item.classList.contains('is-current')).dataset.stage,
  failedStages: stages.filter((item) => item.classList.contains('is-error')).map((item) => item.dataset.stage),
  activityHasRetrieveError: selectors['[data-activity-list]'].innerHTML.includes('<strong>Retrieve</strong>') && selectors['[data-activity-list]'].innerHTML.includes('activity-stage--error')
}));
''')
    assert result == {
        "step": "Step 1 of 5",
        "currentStage": "brief",
        "failedStages": [],
        "activityHasRetrieveError": False,
    }


def test_failed_run_with_stage_marks_only_supplied_activity_stage() -> None:
    result = run_node(
        "let state = TalentGraphWorkflow.createWorkflowState({query: 'backend engineer'}).transition({type: 'error', error: 'Match failed.', stage: 'match'}); const activity = TalentGraphWorkflow.getActivityStages(state, {mode: 'preview'}); console.log(JSON.stringify({failed: activity.filter((stage) => stage.status === 'error').map((stage) => stage.id), detail: activity.find((stage) => stage.id === 'match').detail}));"
    )
    assert result == {"failed": ["match"], "detail": "Match failed."}


def test_failed_run_without_stage_keeps_activity_failure_run_level() -> None:
    result = run_browser(r'''
const form = selectors['[data-query-form]'];
const submitEvent = { preventDefault() {}, currentTarget: form };
await form.listeners.submit(submitEvent);
await form.listeners.submit(submitEvent);
console.log(JSON.stringify({
  step: selectors['[data-workflow-step]'].textContent,
  failedStages: stages.filter((item) => item.classList.contains('is-error')).map((item) => item.dataset.stage),
  hasRetrieveFailure: selectors['[data-activity-list]'].innerHTML.includes('<strong>Retrieve</strong>') && selectors['[data-activity-list]'].innerHTML.includes('activity-stage--error'),
  note: selectors['[data-workflow-note]'].textContent
}));
''')
    assert result == {
        "step": "Step 1 of 5",
        "failedStages": [],
        "hasRetrieveFailure": False,
        "note": "The run stopped before matching. Fix the connection or broaden the brief, then retry.",
    }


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


def test_preview_detail_header_tracks_selected_role() -> None:
    result = run_browser(r'''
selectRole('preview-01');
selectRole('preview-02');
console.log(JSON.stringify({ detailId: selectors['[data-detail-id]'].textContent }));
''')
    assert result == {"detailId": "Preview 02"}


def test_live_tailored_panel_is_reviewable_and_selection_does_not_fabricate() -> None:
    result = run_browser(r'''
const form = selectors['[data-query-form]'];
const submitEvent = { preventDefault() {}, currentTarget: form };
await form.listeners.submit(submitEvent);
const tailored = { html: selectors['[data-detail-content]'].innerHTML, tailorCurrent: stages.find((item) => item.dataset.stage === 'tailor').classList.contains('is-current') };
selectRole('live-2');
console.log(JSON.stringify({ tailored, missing: selectors['[data-detail-content]'].innerHTML }));
''')
    assert "Draft from the current live run" in result["tailored"]["html"]
    assert "&lt;script&gt;draft&lt;/script&gt;" in result["tailored"]["html"]
    assert result["tailored"]["tailorCurrent"] is True
    assert "No tailored draft for this role" in result["missing"]
    assert "Built APIs" not in result["missing"]


def test_workbench_sections_use_navigation_links_not_tabs() -> None:
    html = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "dashboard" / "app.js").read_text(encoding="utf-8")
    assert '<nav class="view-switch" aria-label="Workbench sections">' in html
    assert 'role="tab"' not in html
    assert 'role="tabpanel"' not in html
    assert 'aria-controls="matches-panel"' not in html
    assert 'aria-selected' not in html
    assert 'aria-selected="${role.id === state.selectedId}"' in app
    assert '<div class="panel table-panel" id="matches-panel" data-panel="matches">' in html
    assert '<div class="panel table-panel" id="matches-panel" aria-labelledby="matches-title"' not in html
    assert 'href="#matches" aria-current="location" data-view="matches"' in html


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
console.log(JSON.stringify({ loading, duplicateSubmitCount, successUrl, errorState, emptyState, emptyUrl, applicationsUrl, popstate, navAfterPopstate, navAfterAnchor, pushStateCount, replaceStateCount }));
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
    assert result["pushStateCount"] == 1


def test_dashboard_user_navigation_pushes_history_and_restores_role_view_and_scroll() -> None:
    result = run_browser(r'''
window.scrollY = 240;
selectRole('preview-01');
const roleEntry = window.history.state.dashboard;
window.scrollY = 480;
views[2].listeners.click({ preventDefault() {} });
const viewEntry = window.history.state.dashboard;
window.location.href = 'http://localhost/dashboard/?role=preview-03&view=applications';
listeners.popstate({ state: { dashboard: { role: 'preview-03', view: 'applications', scrollY: 123 } } });
console.log(JSON.stringify({
  pushes: pushStateCount,
  roleEntry,
  viewEntry,
  restoredRole: selectors['[data-detail-content]'].innerHTML.includes('Applied AI Engineer'),
  restoredView: primaryNav.find((link) => link.classList.contains('is-current')).dataset.view,
  restoredScroll: window.scrollY
}));
''')
    assert result == {
        "pushes": 2,
        "roleEntry": {"role": "preview-01", "view": "gaps", "scrollY": 240},
        "viewEntry": {"role": "preview-01", "view": "applications", "scrollY": 480},
        "restoredRole": True,
        "restoredView": "applications",
        "restoredScroll": 123,
    }
