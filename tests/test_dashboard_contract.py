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
