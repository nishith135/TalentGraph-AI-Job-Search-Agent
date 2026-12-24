const PREVIEW = {
  matches: [
    { id: "preview-01", title: "Backend Platform Engineer", company: "Example company", source: "Preview source", score: "0.86", label: "strong evidence", summary: "Python and PostgreSQL are present in the role brief and the selected resume.", evidence: [["Python", "present"], ["PostgreSQL", "present"], ["Platform systems", "review"]], gaps: [["Kubernetes", "role mention"], ["Observability", "role mention"]] },
    { id: "preview-02", title: "Data Infrastructure Engineer", company: "Example company", source: "Preview source", score: "0.79", label: "review fit", summary: "The role aligns with data pipelines; infrastructure ownership needs a closer read.", evidence: [["Python", "present"], ["Data pipelines", "present"], ["Terraform", "gap"]], gaps: [["Terraform", "role mention"], ["Airflow", "role mention"]] },
    { id: "preview-03", title: "Applied AI Engineer", company: "Example company", source: "Preview source", score: "0.73", label: "review fit", summary: "The role is adjacent to the current profile and needs tailoring review before an application.", evidence: [["Python", "present"], ["Model APIs", "review"], ["Evaluation", "gap"]], gaps: [["Evaluation", "role mention"], ["Model serving", "role mention"]] }
  ]
};

let workflow = globalThis.TalentGraphWorkflow.createWorkflowState();
const initialUrl = readUrlState();
const state = { matches: PREVIEW.matches, tailoredResumes: [], selectedId: initialUrl.selectedRole || "preview-01", activeView: initialUrl.view, mode: "preview", apiBase: sessionStorage.getItem("tg-api-base") || "http://127.0.0.1:8000", token: sessionStorage.getItem("tg-token") || "", managedResumeRef: sessionStorage.getItem("tg-managed-resume-ref") || "", managedResumeSha256: sessionStorage.getItem("tg-managed-resume-sha256") || "", proposal: null, actionBusy: null };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function selectedRole() { return state.matches.find((role) => role.id === state.selectedId) || state.matches[0]; }
function selectedTailoredResume() { return state.tailoredResumes.find((draft) => draft.jobId === state.selectedId); }
function selectedApplicationJob() { return selectedRole()?.job || null; }
function hasValidResumeSettings() { return state.managedResumeRef.startsWith("managed://") && /^[0-9a-f]{64}$/i.test(state.managedResumeSha256); }
function explicitRecipient(job) {
  if (!job || typeof job !== "object") return null;
  const email = "[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9-]+(?:\\.[A-Z0-9-]+)+";
  const labelled = new RegExp(`(?:application\\s+email|apply\\s+email|application\\s+contact|contact\\s+email|contact|send\\s+(?:your\\s+)?application\\s+to|apply\\s+to|email)\\s*[:=-]\\s*(${email})`, "gi");
  const explicit = [job.apply_email, job.application_email].filter((value) => typeof value === "string").flatMap((value) => value.match(new RegExp(`\\b(${email})\\b`, "gi")) || []);
  const labelledMatches = [job.description, job.job_description, job.text].filter((value) => typeof value === "string").flatMap((value) => [...value.matchAll(labelled)].map((match) => match[1]));
  const addresses = [...new Set([...explicit, ...labelledMatches].map((value) => value.toLowerCase()))];
  return addresses.length === 1 ? addresses[0] : null;
}
function hasExplicitRecipient(job) { return Boolean(explicitRecipient(job)); }
function safeHttpUrl(value) {
  try { const url = new URL(String(value)); return ["http:", "https:"].includes(url.protocol) ? url.href : null; } catch (_error) { return null; }
}
function prepareReadiness() {
  const role = selectedRole();
  const draft = selectedTailoredResume();
  const job = selectedApplicationJob();
  if (state.mode !== "live") return { ready: false, reason: "Preview rows cannot create a proposal. Run a live match first." };
  if (!role || !draft) return { ready: false, reason: "Prepare stays disabled until this live role has a matching tailored draft." };
  if (!job?.source && !job?.provider) return { ready: false, reason: "Prepare stays disabled because the live role did not include a source reference." };
  if (!hasExplicitRecipient(job)) return { ready: false, reason: "Prepare stays disabled because the live role has no single explicit application recipient." };
  if (!state.managedResumeRef || !state.managedResumeSha256) return { ready: false, reason: "Prepare stays disabled until both the managed resume reference and SHA-256 are present in Connection settings." };
  if (!hasValidResumeSettings()) return { ready: false, reason: "Prepare stays disabled until the managed resume reference starts with managed:// and the SHA-256 is 64 hexadecimal characters." };
  return { ready: true, reason: "This live role and tailored draft are ready to prepare for review." };
}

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
  const currentStage = workflow.status === "loading" ? "retrieve" : workflow.status === "idle" ? "brief" : workflow.status === "error" ? (activity.find((stage) => stage.status === "error")?.id || "brief") : state.proposal ? "review" : hasTailoredData ? "tailor" : "match";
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
  $("[data-workflow-note]").textContent = workflow.status === "loading" ? "Retrieve is running. Tailoring and review will use only the returned live run." : workflow.status === "error" ? "The run stopped before matching. Fix the connection or broaden the brief, then retry." : state.proposal ? "The proposal is open for review. Nothing is delivered by this dashboard." : state.mode === "preview" ? "Preview rows are clearly marked. Tailoring is unavailable until a live run." : hasTailoredData ? "A tailored draft is ready to review against the current live run." : "No tailored draft was returned by the current live run.";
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
  const readiness = prepareReadiness();
  const job = selectedApplicationJob();
  const recipient = explicitRecipient(job);
  const postingUrl = safeHttpUrl(job?.redirect_url || job?.url || job?.job_url);
  const contactPanel = state.mode !== "live"
    ? `<section class="contact-review"><p class="detail-label">Application contact</p><h4>Available after a live run</h4><p class="detail-note">Preview rows do not contain recruiter or application contact data.</p></section>`
    : recipient
      ? `<section class="contact-review"><p class="detail-label">Application contact</p><h4>${escapeHtml(recipient)}</h4><p class="detail-note">This address was exposed by the returned job posting. Verify it before emailing.</p>${postingUrl ? `<a class="row-action" href="${escapeHtml(postingUrl)}" target="_blank" rel="noopener noreferrer">Open original posting</a>` : ""}</section>`
      : `<section class="contact-review contact-review--empty"><p class="detail-label">Application contact</p><h4>No single contact found</h4><p class="detail-note">The returned posting did not expose one unambiguous application email. TalentGraph will not invent one.</p>${postingUrl ? `<a class="row-action" href="${escapeHtml(postingUrl)}" target="_blank" rel="noopener noreferrer">Check original posting</a>` : ""}</section>`;
  const tailoringPanel = contactPanel + (state.mode === "preview"
    ? `<section class="tailored-review" data-tailored-review><p class="detail-label">Tailor</p><h4>Tailoring unavailable in preview</h4><p class="detail-note">Run a live match to review a tailored draft based on returned role evidence.</p></section>`
    : draft
      ? `<section class="tailored-review" data-tailored-review><p class="detail-label">Tailored resume draft</p><h4>Review before using</h4><p class="tailored-provenance">Draft from the current live run · ${escapeHtml(draft.jobTitle)} at ${escapeHtml(draft.company)}</p><p class="detail-summary">${escapeHtml(draft.summary)}</p><span class="detail-label">Suggested bullets</span><ul class="tailored-list">${draft.bullets.map((bullet) => `<li>${escapeHtml(bullet)}</li>`).join("")}</ul><span class="detail-label">Skill gaps to check</span>${draft.gaps.length ? `<ul class="tailored-list tailored-list--gaps">${draft.gaps.map((gap) => `<li>${escapeHtml(gap)}</li>`).join("")}</ul>` : `<p class="detail-note">No skill gaps were returned for this draft.</p>`}</section>`
      : `<section class="tailored-review tailored-review--error" data-tailored-review><p class="detail-label">Tailor</p><h4>No tailored draft for this role</h4><p class="detail-note">The current live run did not return a draft matched to this selected role. Nothing has been filled in.</p></section>`);
  $("[data-detail-id]").textContent = role.id.replace(/^preview-/i, "Preview ");
  const prepareDisabled = !readiness.ready || Boolean(state.actionBusy);
  $("[data-detail-content]").innerHTML = `<h3 id="detail-title">${escapeHtml(role.title)}</h3><p class="detail-company">${escapeHtml(role.company)} — ${escapeHtml(role.source)}</p><hr class="detail-rule"><span class="detail-label">Match summary</span><p class="detail-summary">${escapeHtml(role.summary)}</p><hr class="detail-rule"><span class="detail-label">Evidence register</span><ul class="evidence-list">${role.evidence.map(([name, value]) => `<li><span>${escapeHtml(name)}</span><span class="num">${escapeHtml(value)}</span></li>`).join("")}</ul>${tailoringPanel}<div class="detail-actions"><button class="btn btn--primary btn--wide" type="button" data-prepare aria-disabled="${prepareDisabled}" ${prepareDisabled ? "disabled" : ""}>Prepare application review</button><button class="btn btn--quiet btn--wide" type="button" data-open-gaps>Open skill gaps</button></div><p class="detail-note" data-detail-note>${escapeHtml(readiness.reason)}</p>`;
  const prepareButton = $("[data-prepare]");
  const prepareNote = $("[data-detail-note]");
  prepareNote?.setAttribute("id", "prepare-note");
  prepareButton?.setAttribute("aria-describedby", "prepare-note");
  prepareButton?.addEventListener("click", prepareProposal);
  $("[data-open-gaps]")?.addEventListener("click", () => activateViewWithUrl("gaps"));
}

function proposalStatusLabel(status) {
  return ({ ready_for_review: "Ready for review", approved: "Approved", cancelled: "Cancelled", failed: "Dry-run failed", sent: "Dry-run complete" })[status] || "Unknown status";
}

function renderApplicationPanel() {
  const panel = $("[data-application-panel]");
  if (!panel) return;
  if (!state.proposal) {
    panel.innerHTML = `<div class="application-empty"><div class="register-row"><span>Current workspace</span><strong data-application-state>Nothing prepared</strong></div><div class="register-row"><span>Delivery mode</span><strong>Dry run by default</strong></div><p class="panel-note">Prepare a proposal from a selected live role with a matching tailored draft and managed resume settings. The API response is the source of truth.</p></div>`;
    return;
  }
  const proposal = state.proposal;
  const status = proposal.status;
  const canApprove = status === "ready_for_review";
  const canCancel = ["ready_for_review", "approved", "failed"].includes(status);
  const canSend = status === "approved";
  const busy = Boolean(state.actionBusy);
  const mailto = status === "approved" && proposal.recipient?.email ? `mailto:${encodeURIComponent(proposal.recipient.email)}?subject=${encodeURIComponent(proposal.subject)}&body=${encodeURIComponent(proposal.body)}` : null;
  panel.innerHTML = `<section class="proposal-review" data-proposal-review aria-labelledby="proposal-title"><div class="proposal-review__head"><div><p class="detail-label">Proposal review</p><h3 id="proposal-title" tabindex="-1" data-proposal-title>Review before any delivery</h3></div><span class="proposal-status" data-proposal-status>${escapeHtml(proposalStatusLabel(status))}</span></div><dl class="proposal-register"><div><dt>Recipient</dt><dd>${escapeHtml(proposal.recipient?.email || "Not provided")}</dd></div><div><dt>Subject</dt><dd>${escapeHtml(proposal.subject)}</dd></div><div><dt>Resume reference</dt><dd>${escapeHtml(proposal.resume_path)}</dd></div><div><dt>Status</dt><dd>${escapeHtml(proposalStatusLabel(status))}</dd></div></dl><div class="proposal-body"><span class="detail-label">Body</span><p data-proposal-body>${escapeHtml(proposal.body)}</p></div><p class="panel-note" data-proposal-note>${status === "sent" ? "Dry-run complete. No email was sent." : "This proposal stays reviewable until you choose an action."}</p><div class="proposal-actions"><button class="btn btn--primary" type="button" data-proposal-action="approve" ${canApprove && !busy ? "" : "disabled"}>Approve</button>${mailto ? `<a class="btn btn--quiet" href="${escapeHtml(mailto)}">Open in email app</a>` : ""}<button class="btn btn--quiet" type="button" data-proposal-action="cancel" ${canCancel && !busy ? "" : "disabled"}>Cancel</button><button class="btn btn--quiet" type="button" data-proposal-action="send" ${canSend && !busy ? "" : "disabled"}>Render dry-run</button></div></section>`;
  if (typeof panel.querySelectorAll === "function") $$('[data-proposal-action]', panel).forEach((button) => button.addEventListener("click", () => runProposalAction(button.dataset.proposalAction)));
}

function focusProposalReview() {
  const focus = () => $("[data-proposal-title]")?.focus();
  if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(focus); else focus();
}

async function prepareProposal(event) {
  event.preventDefault();
  if (state.actionBusy) return;
  const readiness = prepareReadiness();
  if (!readiness.ready) { setStatus(readiness.reason, true); renderDetail(); return; }
  const draft = selectedTailoredResume();
  state.actionBusy = "prepare";
  renderDetail();
  setStatus("Preparing a proposal for review. Nothing will be sent.");
  let prepared = false;
  try {
    state.proposal = await globalThis.TalentGraphApi.prepareApplication({ apiBase: state.apiBase, token: state.token, job: selectedApplicationJob(), tailoredResume: { job_title: draft.jobTitle, company: draft.company, tailored_summary: draft.summary, tailored_bullets: draft.bullets, skill_gaps: draft.gaps }, resumePath: state.managedResumeRef, resumeSha256: state.managedResumeSha256.toLowerCase() });
    prepared = true;
    setStatus("Proposal prepared for review. Nothing was sent.");
  } catch (error) {
    setStatus(error.message || "The proposal could not be prepared. Check the connection and try again.", true);
  } finally {
    state.actionBusy = null;
    renderDetail(); renderApplicationPanel(); renderWorkflow();
  }
  if (prepared) { activateViewWithUrl("applications", { push: true }); focusProposalReview(); }
}

async function runProposalAction(action) {
  if (state.actionBusy || !state.proposal) return;
  const proposalId = state.proposal.proposal_id;
  state.actionBusy = action;
  renderApplicationPanel();
  try {
    if (action === "approve") {
      await globalThis.TalentGraphApi.approveApplication({ apiBase: state.apiBase, token: state.token, proposalId });
      state.proposal = { ...state.proposal, status: "approved" };
      setStatus("Proposal approved. Send dry-run remains a separate action.");
    } else if (action === "cancel") {
      state.proposal = await globalThis.TalentGraphApi.cancelApplication({ apiBase: state.apiBase, token: state.token, proposalId });
      setStatus("Proposal cancelled. No email was sent.");
    } else if (action === "send") {
      await globalThis.TalentGraphApi.sendApplication({ apiBase: state.apiBase, token: state.token, proposalId });
      state.proposal = { ...state.proposal, status: "sent" };
      setStatus("Dry-run complete. No email was sent.");
    }
  } catch (error) {
    setStatus(error.message || "The application action could not be completed. Try again.", true);
  } finally {
    state.actionBusy = null;
    renderApplicationPanel(); renderWorkflow(); focusProposalReview();
  }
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
    state.matches = run.matches; state.tailoredResumes = run.tailoredResumes || []; state.mode = "live"; state.proposal = null; state.selectedId = state.matches[0]?.id || null;
    if (run.resumeRef && run.resumeSha256) { state.managedResumeRef = run.resumeRef; state.managedResumeSha256 = run.resumeSha256.toLowerCase(); sessionStorage.setItem("tg-managed-resume-ref", state.managedResumeRef); sessionStorage.setItem("tg-managed-resume-sha256", state.managedResumeSha256); }
    syncUrlState();
    $("[data-table-error]").hidden = true; renderRows(); renderDetail(); renderGaps(); renderApplicationPanel(); setConnection(true);
    setStatus(workflow.status === "empty" ? "No matched roles found. Try a broader role brief." : `Loaded ${state.matches.length} matched role${state.matches.length === 1 ? "" : "s"}.`);
  } catch (error) {
    workflow = workflow.transition({ type: "error", error: error.message || "The job search could not be completed. Try again.", stage: error.stage });
    state.matches = []; state.tailoredResumes = []; state.proposal = null; state.selectedId = null; state.mode = "preview"; syncUrlState();
    $("[data-table-error]").hidden = false; $("[data-table-error-message]").textContent = workflow.error;
    setConnection(false); renderRows(); renderDetail(); renderGaps(); renderApplicationPanel(); setStatus(workflow.error, true);
  }
  finally { button.disabled = false; button.textContent = "Run match"; $("#query").disabled = false; $("#resume").disabled = false; $("[data-query-form]").removeAttribute("aria-busy"); renderWorkflow(); }
}

function initSettings() {
  const dialog = $("[data-settings-dialog]");
  const trigger = $("[data-open-settings]");
  const restoreTriggerFocus = () => { const restore = () => trigger.focus(); if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(restore); else restore(); };
  trigger.addEventListener("click", () => { $("#api-base").value = state.apiBase; $("#api-token").value = state.token; $("#managed-resume-ref").value = state.managedResumeRef; $("#managed-resume-sha256").value = state.managedResumeSha256; dialog.showModal(); });
  $("[data-save-settings]").addEventListener("click", () => {
    const apiBase = $("#api-base").value.trim() || "http://127.0.0.1:8000";
    const managedResumeRef = $("#managed-resume-ref").value.trim();
    const managedResumeSha256 = $("#managed-resume-sha256").value.trim().toLowerCase();
    if (!globalThis.TalentGraphApi.isAllowedApiOrigin(apiBase)) {
      const message = "Connection blocked: use the same dashboard origin or a localhost/127.0.0.1 API. Remote origins require a trusted deployment allowlist.";
      const settingsStatus = $("[data-settings-status]");
      if (settingsStatus) settingsStatus.textContent = message;
      setStatus(message, true);
      return;
    }
    if (managedResumeRef && !managedResumeRef.startsWith("managed://")) {
      const message = "Use the managed:// resume reference supplied by the resume manager.";
      $("[data-settings-status]").textContent = message; setStatus(message, true); return;
    }
    if (managedResumeSha256 && !/^[0-9a-f]{64}$/.test(managedResumeSha256)) {
      const message = "Enter the complete 64-character hexadecimal SHA-256 for the managed resume.";
      $("[data-settings-status]").textContent = message; setStatus(message, true); return;
    }
    state.apiBase = apiBase; state.token = $("#api-token").value.trim(); state.managedResumeRef = managedResumeRef; state.managedResumeSha256 = managedResumeSha256; sessionStorage.setItem("tg-api-base", state.apiBase); sessionStorage.setItem("tg-token", state.token); sessionStorage.setItem("tg-managed-resume-ref", state.managedResumeRef); sessionStorage.setItem("tg-managed-resume-sha256", state.managedResumeSha256); renderDetail(); setStatus("Connection and managed resume settings saved for this browser session."); dialog.close();
  });
  dialog.addEventListener("close", restoreTriggerFocus);
}

$("[data-query-form]").addEventListener("submit", runMatch); initSettings(); renderRows(); renderDetail(); renderGaps(); renderApplicationPanel();
$$('[data-view]').forEach((tab) => tab.addEventListener("click", (event) => { event.preventDefault(); activateViewWithUrl(tab.dataset.view, { push: true }); }));
$("[data-focus-query]").addEventListener("click", () => { $("#query").focus(); window.scrollTo({ top: 0, behavior: scrollBehavior() }); });
$("[data-retry]").addEventListener("click", () => { $("#query").value = workflow.query; $("[data-query-form]").requestSubmit(); });
window.addEventListener("popstate", (event = {}) => { const urlState = readUrlState(); state.selectedId = urlState.selectedRole || state.matches[0]?.id || null; renderRows(); renderDetail(); renderApplicationPanel(); activateViewWithUrl(urlState.view, { scroll: false, updateUrl: false }); restoreScroll(event.state?.dashboard?.scrollY); });
syncUrlState();
activateViewWithUrl(state.activeView, { scroll: false, updateUrl: false });
renderWorkflow();
