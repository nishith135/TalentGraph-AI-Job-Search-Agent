const PREVIEW = {
  matches: [
    { id: "preview-01", title: "Backend Platform Engineer", company: "Example company", source: "Preview source", score: "0.86", label: "strong evidence", summary: "Python and PostgreSQL are present in the role brief and the selected resume.", evidence: [["Python", "present"], ["PostgreSQL", "present"], ["Platform systems", "review"]], gaps: [["Kubernetes", "role mention"], ["Observability", "role mention"]] },
    { id: "preview-02", title: "Data Infrastructure Engineer", company: "Example company", source: "Preview source", score: "0.79", label: "review fit", summary: "The role aligns with data pipelines; infrastructure ownership needs a closer read.", evidence: [["Python", "present"], ["Data pipelines", "present"], ["Terraform", "gap"]], gaps: [["Terraform", "role mention"], ["Airflow", "role mention"]] },
    { id: "preview-03", title: "Applied AI Engineer", company: "Example company", source: "Preview source", score: "0.73", label: "review fit", summary: "The role is adjacent to the current profile and needs tailoring review before an application.", evidence: [["Python", "present"], ["Model APIs", "review"], ["Evaluation", "gap"]], gaps: [["Evaluation", "role mention"], ["Model serving", "role mention"]] }
  ]
};

let workflow = globalThis.TalentGraphWorkflow.createWorkflowState();
const initialUrl = readUrlState();
const state = { matches: PREVIEW.matches, tailoredResumes: [], selectedId: initialUrl.selectedRole || "preview-01", activeView: initialUrl.view, mode: "preview", apiBase: sessionStorage.getItem("tg-api-base") || "http://127.0.0.1:8000", token: sessionStorage.getItem("tg-token") || "" };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function selectedRole() { return state.matches.find((role) => role.id === state.selectedId) || state.matches[0]; }
function selectedTailoredResume() { return state.tailoredResumes.find((draft) => draft.jobId === state.selectedId); }

function readUrlState() {
  const params = new URLSearchParams(window.location.search);
  const view = ["matches", "gaps", "applications"].includes(params.get("view")) ? params.get("view") : "matches";
  return { selectedRole: params.get("role"), view };
}

function historyState(scrollY = window.scrollY) {
  return { dashboard: { role: state.selectedId || null, view: state.activeView, scrollY: Number(scrollY) || 0 } };
}

function syncUrlState({ mode = "replace", scrollY = window.scrollY } = {}) {
  const url = new URL(window.location.href);
  if (state.selectedId) url.searchParams.set("role", state.selectedId); else url.searchParams.delete("role");
  url.searchParams.set("view", state.activeView);
  const method = mode === "push" ? "pushState" : "replaceState";
  window.history[method](historyState(scrollY), "", url);
}

function captureHistoryScroll() {
  const current = window.history.state;
  window.history.replaceState({ ...(current || {}), dashboard: { ...(current?.dashboard || {}), scrollY: Number(window.scrollY) || 0 } }, "", window.location.href);
}

function renderWorkflow() {
  const hasTailoredData = state.mode === "live" && state.tailoredResumes.length > 0;
  const activity = globalThis.TalentGraphWorkflow.getActivityStages(workflow, state);
  const currentStage = workflow.status === "loading" ? "retrieve" : workflow.status === "idle" ? "brief" : workflow.status === "error" ? (activity.find((stage) => stage.status === "error")?.id || "brief") : hasTailoredData ? "tailor" : "match";
  $$('[data-stage]').forEach((item, index) => {
    item.classList.toggle("is-current", item.dataset.stage === currentStage);
    const stage = activity[index];
    item.classList.toggle("is-complete", stage?.status === "complete");
    item.classList.toggle("is-loading", stage?.status === "loading");
    item.classList.toggle("is-error", stage?.status === "error");
    if (item.dataset.stage === "tailor") item.classList.toggle("is-locked", stage?.status === "idle" && state.mode === "preview");
    if (item.dataset.stage === "review") item.classList.toggle("is-locked", stage?.status === "idle");
    if (item.dataset.stage === currentStage) item.setAttribute("aria-current", "step"); else item.removeAttribute("aria-current");
  });
  const step = ["brief", "retrieve", "match", "tailor", "review"].indexOf(currentStage) + 1;
  $("[data-workflow-step]").textContent = `Step ${step} of 5`;
  $("[data-workflow-note]").textContent = workflow.status === "loading" ? "Retrieve is running. Tailoring and review will use only the returned live run." : workflow.status === "error" ? "The run stopped before matching. Fix the connection or broaden the brief, then retry." : state.mode === "preview" ? "Preview rows are clearly marked. Tailoring is unavailable until a live run." : hasTailoredData ? "A tailored draft is ready to review against the current live run." : "No tailored draft was returned by the current live run.";
  renderActivity(activity);
}

function renderActivity(activity) {
  const panel = $("[data-agent-activity]");
  if (!panel) return;
  const hasLiveRun = state.mode === "live" || workflow.status === "loading" || workflow.status === "error";
  const overall = workflow.status === "loading" ? "Live run in progress" : workflow.status === "error" ? "Run stopped" : hasLiveRun ? "Live run status" : "Preview only";
  $("[data-activity-status]").textContent = overall;
  $("[data-activity-list]").innerHTML = activity.map((stage) => `<li class="activity-stage activity-stage--${stage.status}"><span class="activity-stage__marker" aria-hidden="true"></span><span class="activity-stage__copy"><strong>${escapeHtml(stage.label)}</strong><small>${escapeHtml(stage.detail)}</small></span><span class="activity-stage__state">${escapeHtml(stage.status)}</span></li>`).join("");
  panel.setAttribute("aria-busy", workflow.status === "loading" ? "true" : "false");
}

function renderRows() {
  const rows = $("[data-role-rows]");
  rows.innerHTML = state.matches.map((role) => `<tr class="${role.id === state.selectedId ? "is-selected" : ""}" data-role-id="${escapeHtml(role.id)}" tabindex="0" aria-selected="${role.id === state.selectedId}"><td><span class="role-title">${role.id === state.selectedId ? '<span class="role-selection-check" aria-hidden="true">✓</span>' : ""}${escapeHtml(role.title)}</span><span class="role-company">${escapeHtml(role.company)}</span></td><td>${escapeHtml(role.source)}</td><td><span class="fit-score">${escapeHtml(role.score)}</span><span class="fit-label">${escapeHtml(role.label)}</span></td><td><button class="row-action" type="button" data-select-role="${escapeHtml(role.id)}">Inspect</button></td></tr>`).join("");
  $("[data-result-count]").textContent = state.mode === "preview" ? "Preview rows" : `${state.matches.length} matched roles`;
  const isEmpty = workflow.status === "empty" || (workflow.status === "idle" && state.matches.length === 0);
  const isLoading = workflow.status === "loading";
  const isError = workflow.status === "error";
  $("[data-table-loading]").hidden = !isLoading;
  $("[data-table-empty]").hidden = !isEmpty;
  $("[data-table-error]").hidden = !isError;
  $(".table-wrap").hidden = isLoading || isEmpty || isError;
  $$("[data-select-role]").forEach((button) => button.addEventListener("click", () => selectRole(button.dataset.selectRole)));
  $$("[data-role-id]").forEach((row) => row.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); selectRole(row.dataset.roleId); } }));
}

function renderDetail() {
  const role = selectedRole();
  if (!role) { $("[data-detail-content]").innerHTML = "<p>Choose a role to inspect its evidence.</p>"; return; }
  const draft = selectedTailoredResume();
  const tailoringPanel = state.mode === "preview"
    ? `<section class="tailored-review" data-tailored-review><p class="detail-label">Tailor</p><h4>Tailoring unavailable in preview</h4><p class="detail-note">Run a live match to review a tailored draft based on returned role evidence.</p></section>`
    : draft
      ? `<section class="tailored-review" data-tailored-review><p class="detail-label">Tailored resume draft</p><h4>Review before using</h4><p class="tailored-provenance">Draft from the current live run · ${escapeHtml(draft.jobTitle)} at ${escapeHtml(draft.company)}</p><p class="detail-summary">${escapeHtml(draft.summary)}</p><span class="detail-label">Suggested bullets</span><ul class="tailored-list">${draft.bullets.map((bullet) => `<li>${escapeHtml(bullet)}</li>`).join("")}</ul><span class="detail-label">Skill gaps to check</span>${draft.gaps.length ? `<ul class="tailored-list tailored-list--gaps">${draft.gaps.map((gap) => `<li>${escapeHtml(gap)}</li>`).join("")}</ul>` : `<p class="detail-note">No skill gaps were returned for this draft.</p>`}</section>`
      : `<section class="tailored-review tailored-review--error" data-tailored-review><p class="detail-label">Tailor</p><h4>No tailored draft for this role</h4><p class="detail-note">The current live run did not return a draft matched to this selected role. Nothing has been filled in.</p></section>`;
  $("[data-detail-id]").textContent = role.id.replace(/^preview-/i, "Preview ");
  $("[data-detail-content]").innerHTML = `<h3 id="detail-title">${escapeHtml(role.title)}</h3><p class="detail-company">${escapeHtml(role.company)} — ${escapeHtml(role.source)}</p><hr class="detail-rule"><span class="detail-label">Match summary</span><p class="detail-summary">${escapeHtml(role.summary)}</p><hr class="detail-rule"><span class="detail-label">Evidence register</span><ul class="evidence-list">${role.evidence.map(([name, value]) => `<li><span>${escapeHtml(name)}</span><span class="num">${escapeHtml(value)}</span></li>`).join("")}</ul>${tailoringPanel}<div class="detail-actions"><button class="btn btn--primary btn--wide" type="button" data-prepare aria-disabled="true" disabled>Prepare application review</button><button class="btn btn--quiet btn--wide" type="button" data-open-gaps>Open skill gaps</button></div><p class="detail-note" data-detail-note>${state.mode === "preview" ? "Preview data cannot create an application record." : "The API result does not yet include the managed resume reference required to prepare this proposal."}</p>`;
  const prepareButton = $("[data-prepare]");
  const prepareNote = $("[data-detail-note]");
  prepareNote?.setAttribute("id", "prepare-note");
  prepareButton?.setAttribute("aria-describedby", "prepare-note");
  $("[data-open-gaps]")?.addEventListener("click", () => activateViewWithUrl("gaps"));
}

function renderGaps() {
  const gaps = state.matches.flatMap((role) => role.gaps).reduce((all, [name]) => { all[name] = (all[name] || 0) + 1; return all; }, {});
  const entries = Object.entries(gaps).sort((a, b) => b[1] - a[1]);
  $("[data-gap-list]").innerHTML = entries.length ? `<ul class="gap-list">${entries.map(([name, count]) => `<li><span>${escapeHtml(name)}</span><strong>${count} role${count === 1 ? "" : "s"}</strong></li>`).join("")}</ul>` : `<div class="state-message"><h3>No gaps loaded</h3><p>Run a matching query to compare the role register with the resume.</p></div>`;
}

function selectRole(id) {
  if (id === state.selectedId) return;
  captureHistoryScroll();
  state.selectedId = id;
  renderRows(); renderDetail();
  $$('[data-role-id]').find((row) => row.dataset.roleId === id)?.focus();
  syncUrlState({ mode: "push" });
}
function prefersReducedMotion() { return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true; }
function scrollBehavior() { return prefersReducedMotion() ? "auto" : "smooth"; }
function activateView(view) { const target = document.getElementById(view); if (target) target.scrollIntoView({ behavior: scrollBehavior(), block: "start" }); }
function setStatus(message, error = false) { const element = $("[data-form-status]"); element.textContent = message; element.classList.toggle("is-error", error); }
function activateViewWithUrl(view, options = {}) {
  const nextView = ["matches", "gaps", "applications"].includes(view) ? view : "matches";
  const changed = nextView !== state.activeView;
  if (options.updateUrl !== false && changed) captureHistoryScroll();
  state.activeView = nextView;
  const target = document.getElementById(state.activeView);
  if (options.scroll !== false && target) target.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
  $$('.view-switch [data-view]').forEach((link) => { const active = link.dataset.view === state.activeView; link.classList.toggle("is-active", active); if (active) link.setAttribute("aria-current", "location"); else link.removeAttribute("aria-current"); });
  $$('.primary-nav [data-view]').forEach((link) => { const active = link.dataset.view === state.activeView; link.classList.toggle("is-current", active); if (active) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current"); });
  if (options.updateUrl !== false) syncUrlState({ mode: options.push && changed ? "push" : "replace" });
}

function restoreScroll(scrollY) {
  if (!Number.isFinite(Number(scrollY))) return;
  const restore = () => window.scrollTo({ top: Number(scrollY), behavior: "auto" });
  if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(restore); else restore();
}
function setConnection(live) { $("[data-connection-state]").classList.toggle("is-live", live); $("[data-connection-label]").textContent = live ? "API connected" : "Preview data"; }
function escapeHtml(value) { return String(value).replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[char])); }

async function runMatch(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const query = $("#query").value.trim();
  if (workflow.status === "loading") return;
  if (!query) { setStatus("Write a role brief before running a match.", true); $("#query").focus(); return; }
  workflow = workflow.transition({ type: "submit", query });
  const button = $("[data-run-button]"); button.disabled = true; button.textContent = "Running match"; $("[data-query-form]").setAttribute("aria-busy", "true"); setStatus("The graph is reviewing the role brief and resume."); renderWorkflow(); renderRows();
  $("#query").disabled = true; $("#resume").disabled = true;
  try {
    const run = await globalThis.TalentGraphApi.runSearch({ apiBase: state.apiBase, token: state.token, query, resume: $("#resume").files[0] });
    workflow = workflow.transition({ type: run.status === "empty" ? "empty" : "success", run });
    if (workflow.status === "error") throw new Error(workflow.error);
    state.matches = run.matches; state.tailoredResumes = run.tailoredResumes || []; state.mode = "live"; state.selectedId = state.matches[0]?.id || null; syncUrlState();
    $("[data-table-error]").hidden = true; renderRows(); renderDetail(); renderGaps(); setConnection(true);
    setStatus(workflow.status === "empty" ? "No matched roles found. Try a broader role brief." : `Loaded ${state.matches.length} matched role${state.matches.length === 1 ? "" : "s"}.`);
  } catch (error) {
    workflow = workflow.transition({ type: "error", error: error.message || "The job search could not be completed. Try again.", stage: error.stage });
    state.matches = []; state.tailoredResumes = []; state.selectedId = null; state.mode = "preview"; syncUrlState();
    $("[data-table-error]").hidden = false; $("[data-table-error-message]").textContent = workflow.error;
    setConnection(false); renderRows(); renderDetail(); renderGaps(); setStatus(workflow.error, true);
  }
  finally { button.disabled = false; button.textContent = "Run match"; $("#query").disabled = false; $("#resume").disabled = false; $("[data-query-form]").removeAttribute("aria-busy"); renderWorkflow(); }
}

function initSettings() {
  const dialog = $("[data-settings-dialog]");
  const trigger = $("[data-open-settings]");
  const restoreTriggerFocus = () => { const restore = () => trigger.focus(); if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(restore); else restore(); };
  trigger.addEventListener("click", () => { $("#api-base").value = state.apiBase; $("#api-token").value = state.token; dialog.showModal(); });
  $("[data-save-settings]").addEventListener("click", () => {
    const apiBase = $("#api-base").value.trim() || "http://127.0.0.1:8000";
    if (!globalThis.TalentGraphApi.isAllowedApiOrigin(apiBase)) {
      const message = "Connection blocked: use the same dashboard origin or a localhost/127.0.0.1 API. Remote origins require a trusted deployment allowlist.";
      const settingsStatus = $("[data-settings-status]");
      if (settingsStatus) settingsStatus.textContent = message;
      setStatus(message, true);
      return;
    }
    state.apiBase = apiBase; state.token = $("#api-token").value.trim(); sessionStorage.setItem("tg-api-base", state.apiBase); sessionStorage.setItem("tg-token", state.token); setStatus("Connection saved for this browser session."); dialog.close();
  });
  dialog.addEventListener("close", restoreTriggerFocus);
}

$("[data-query-form]").addEventListener("submit", runMatch); initSettings(); renderRows(); renderDetail(); renderGaps();
$$('[data-view]').forEach((tab) => tab.addEventListener("click", (event) => { event.preventDefault(); activateViewWithUrl(tab.dataset.view, { push: true }); }));
$("[data-focus-query]").addEventListener("click", () => { $("#query").focus(); window.scrollTo({ top: 0, behavior: scrollBehavior() }); });
$("[data-retry]").addEventListener("click", () => { $("#query").value = workflow.query; $("[data-query-form]").requestSubmit(); });
window.addEventListener("popstate", (event = {}) => { const urlState = readUrlState(); state.selectedId = urlState.selectedRole || state.matches[0]?.id || null; renderRows(); renderDetail(); activateViewWithUrl(urlState.view, { scroll: false, updateUrl: false }); restoreScroll(event.state?.dashboard?.scrollY); });
syncUrlState();
activateViewWithUrl(state.activeView, { scroll: false, updateUrl: false });
renderWorkflow();
