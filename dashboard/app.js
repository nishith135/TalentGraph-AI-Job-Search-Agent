const PREVIEW = {
  matches: [
    { id: "preview-01", title: "Backend Platform Engineer", company: "Example company", source: "Preview source", score: "0.86", label: "strong evidence", summary: "Python and PostgreSQL are present in the role brief and the selected resume.", evidence: [["Python", "present"], ["PostgreSQL", "present"], ["Platform systems", "review"]], gaps: [["Kubernetes", "role mention"], ["Observability", "role mention"]] },
    { id: "preview-02", title: "Data Infrastructure Engineer", company: "Example company", source: "Preview source", score: "0.79", label: "review fit", summary: "The role aligns with data pipelines; infrastructure ownership needs a closer read.", evidence: [["Python", "present"], ["Data pipelines", "present"], ["Terraform", "gap"]], gaps: [["Terraform", "role mention"], ["Airflow", "role mention"]] },
    { id: "preview-03", title: "Applied AI Engineer", company: "Example company", source: "Preview source", score: "0.73", label: "review fit", summary: "The role is adjacent to the current profile and needs tailoring review before an application.", evidence: [["Python", "present"], ["Model APIs", "review"], ["Evaluation", "gap"]], gaps: [["Evaluation", "role mention"], ["Model serving", "role mention"]] }
  ]
};

const state = { matches: PREVIEW.matches, selectedId: "preview-01", mode: "preview", apiBase: sessionStorage.getItem("tg-api-base") || "http://127.0.0.1:8000", token: sessionStorage.getItem("tg-token") || "" };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function selectedRole() { return state.matches.find((role) => role.id === state.selectedId) || state.matches[0]; }

function renderRows() {
  const rows = $("[data-role-rows]");
  rows.innerHTML = state.matches.map((role) => `<tr class="${role.id === state.selectedId ? "is-selected" : ""}" data-role-id="${escapeHtml(role.id)}" tabindex="0"><td><span class="role-title">${escapeHtml(role.title)}</span><span class="role-company">${escapeHtml(role.company)}</span></td><td>${escapeHtml(role.source)}</td><td><span class="fit-score">${escapeHtml(role.score)}</span><span class="fit-label">${escapeHtml(role.label)}</span></td><td><button class="row-action" type="button" data-select-role="${escapeHtml(role.id)}">Inspect</button></td></tr>`).join("");
  $("[data-result-count]").textContent = state.mode === "preview" ? "Preview rows" : `${state.matches.length} matched roles`;
  $("[data-table-empty]").hidden = state.matches.length !== 0;
  $(".table-wrap").hidden = state.matches.length === 0;
  $$("[data-select-role]").forEach((button) => button.addEventListener("click", () => selectRole(button.dataset.selectRole)));
  $$("[data-role-id]").forEach((row) => row.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); selectRole(row.dataset.roleId); } }));
}

function renderDetail() {
  const role = selectedRole();
  if (!role) { $("[data-detail-content]").innerHTML = "<p>Choose a role to inspect its evidence.</p>"; return; }
  $("[data-detail-id]").textContent = role.id.startsWith("preview") ? "Preview 01" : role.id.slice(0, 8);
  $("[data-detail-content]").innerHTML = `<h3 id="detail-title">${escapeHtml(role.title)}</h3><p class="detail-company">${escapeHtml(role.company)} — ${escapeHtml(role.source)}</p><hr class="detail-rule"><span class="detail-label">Match summary</span><p class="detail-summary">${escapeHtml(role.summary)}</p><hr class="detail-rule"><span class="detail-label">Evidence register</span><ul class="evidence-list">${role.evidence.map(([name, value]) => `<li><span>${escapeHtml(name)}</span><span class="num">${escapeHtml(value)}</span></li>`).join("")}</ul><div class="detail-actions"><button class="btn btn--primary btn--wide" type="button" data-prepare ${state.mode === "preview" ? "aria-disabled=\"true\" disabled" : ""}>Prepare application review</button><button class="btn btn--quiet btn--wide" type="button" data-open-gaps>Open skill gaps</button></div><p class="detail-note" data-detail-note>${state.mode === "preview" ? "Preview data cannot create an application record." : "The proposal will remain dry-run until you approve it."}</p>`;
  $("[data-prepare]")?.addEventListener("click", () => { $("[data-application-state]").textContent = "Review prepared"; $("[data-detail-note]").textContent = "Proposal preparation is connected to the authenticated API boundary."; });
  $("[data-open-gaps]")?.addEventListener("click", () => activateView("gaps"));
}

function renderGaps() {
  const gaps = state.matches.flatMap((role) => role.gaps).reduce((all, [name]) => { all[name] = (all[name] || 0) + 1; return all; }, {});
  const entries = Object.entries(gaps).sort((a, b) => b[1] - a[1]);
  $("[data-gap-list]").innerHTML = entries.length ? `<ul class="gap-list">${entries.map(([name, count]) => `<li><span>${escapeHtml(name)}</span><strong>${count} role${count === 1 ? "" : "s"}</strong></li>`).join("")}</ul>` : `<div class="state-message"><h3>No gaps loaded</h3><p>Run a matching query to compare the role register with the resume.</p></div>`;
}

function selectRole(id) { state.selectedId = id; renderRows(); renderDetail(); }
function activateView(view) { const target = document.getElementById(view); if (target) target.scrollIntoView({ behavior: "smooth", block: "start" }); $$("[data-view]").forEach((tab) => { const active = tab.dataset.view === view; tab.classList.toggle("is-active", active); tab.setAttribute("aria-selected", String(active)); }); }
function setStatus(message, error = false) { const element = $("[data-form-status]"); element.textContent = message; element.classList.toggle("is-error", error); }
function setConnection(live) { $("[data-connection-state]").classList.toggle("is-live", live); $("[data-connection-label]").textContent = live ? "API connected" : "Preview data"; }
function escapeHtml(value) { return String(value).replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[char])); }

async function runMatch(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const query = $("#query").value.trim();
  if (!query) { setStatus("Write a role brief before running a match.", true); $("#query").focus(); return; }
  const button = $("[data-run-button]"); button.disabled = true; button.textContent = "Running match"; setStatus("The graph is reviewing the role brief and resume.");
  const body = new FormData(); body.append("query", query); const file = $("#resume").files[0]; if (file) body.append("resume", file);
  try {
    const headers = state.token ? { Authorization: `Bearer ${state.token}` } : {};
    const response = await fetch(`${state.apiBase.replace(/\/$/, "")}/run`, { method: "POST", headers, body });
    if (!response.ok) throw new Error(response.status === 401 ? "Authentication is required. Add a local access token in Connection." : "The API could not complete this run.");
    const data = await response.json();
    state.matches = (data.matches || []).map((match, index) => ({ id: String(match.job_id || match.id || `result-${index + 1}`), title: match.title || match.job_title || "Untitled role", company: match.company || match.employer || "Unspecified company", source: match.source || match.provider || "API result", score: match.match_score == null ? "—" : String(match.match_score), label: "API result", summary: match.summary || match.reason || "Matched by the TalentGraph pipeline.", evidence: (match.matched_skills || []).map((skill) => [skill, "present"]), gaps: (match.missing_skills || []).map((skill) => [skill, "role mention"]) }));
    state.mode = "live"; state.selectedId = state.matches[0]?.id; renderRows(); renderDetail(); renderGaps(); setConnection(true); setStatus(`Loaded ${state.matches.length} matched role${state.matches.length === 1 ? "" : "s"}.`);
  } catch (error) { $("[data-table-error]").hidden = false; $("[data-table-error-message]").textContent = error.message; setStatus(error.message, true); }
  finally { button.disabled = false; button.textContent = "Run match"; }
}

function initSettings() {
  const dialog = $("[data-settings-dialog]"); $("[data-open-settings]").addEventListener("click", () => { $("#api-base").value = state.apiBase; $("#api-token").value = state.token; dialog.showModal(); });
  $("[data-save-settings]").addEventListener("click", () => { state.apiBase = $("#api-base").value.trim() || "http://127.0.0.1:8000"; state.token = $("#api-token").value.trim(); sessionStorage.setItem("tg-api-base", state.apiBase); sessionStorage.setItem("tg-token", state.token); setStatus("Connection saved for this browser session."); dialog.close(); });
}

$("[data-query-form]").addEventListener("submit", runMatch); initSettings(); renderRows(); renderDetail(); renderGaps();
$$('[data-view]').forEach((tab) => tab.addEventListener("click", () => activateView(tab.dataset.view)));
$("[data-focus-query]").addEventListener("click", () => { $("#query").focus(); window.scrollTo({ top: 0, behavior: "smooth" }); });
$("[data-retry]").addEventListener("click", () => $("[data-query-form]").requestSubmit());
