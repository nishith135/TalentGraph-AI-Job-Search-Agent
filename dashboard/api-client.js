(function (global) {
  "use strict";

  const RUN_TIMEOUT_MS = 30000;
  const PUBLIC_ERRORS = Object.freeze({
    401: "Authentication is required. Add a local access token in Connection.",
    422: "The role brief or resume could not be validated. Check the inputs and try again.",
    500: "The job search could not be completed. Try again."
  });
  const APPLICATION_ERRORS = Object.freeze({
    401: "Authentication is required. Add a local access token in Connection.",
    404: "The application proposal was not found. Prepare it again from the selected role.",
    409: "This application action is no longer available. Review the current proposal state and try again.",
    422: "The application data could not be validated. Check the managed resume reference and SHA-256, then try again.",
    500: "The application workflow could not be completed. Try again.",
    502: "The dry-run message could not be rendered. Try again."
  });
  const ORIGIN_ERROR = "Connection blocked: use the same dashboard origin or a localhost/127.0.0.1 API. Remote origins require a trusted deployment allowlist; the token was not sent.";

  class DashboardError extends Error {
    constructor(message, code = "request_failed", status = 0) {
      super(message);
      this.name = "DashboardError";
      this.code = code;
      this.status = status;
    }
  }

  function toUserError(response) {
    const status = Number(response && response.status) || 0;
    if (PUBLIC_ERRORS[status]) return new DashboardError(PUBLIC_ERRORS[status], `http_${status}`, status);
    return new DashboardError("The TalentGraph API is unavailable. Check the connection and try again.", "http_error", status);
  }

  function toApplicationError(response) {
    const status = Number(response && response.status) || 0;
    return new DashboardError(APPLICATION_ERRORS[status] || "The application workflow is unavailable. Check the connection and try again.", `application_http_${status || "error"}`, status);
  }

  function configuredOrigins() {
    const configured = global.TalentGraphConfig && global.TalentGraphConfig.allowedApiOrigins;
    return Array.isArray(configured) ? configured : [];
  }

  function isAllowedApiOrigin(apiBase, pageOrigin = global.location && global.location.origin) {
    let target;
    let page;
    try {
      target = new URL(String(apiBase || ""), pageOrigin || undefined);
      page = pageOrigin ? new URL(pageOrigin) : null;
    } catch (_error) {
      return false;
    }
    if (!["http:", "https:"].includes(target.protocol) || target.username || target.password) return false;
    if (page && target.origin === page.origin) return true;
    if (["localhost", "127.0.0.1"].includes(target.hostname)) return true;
    return configuredOrigins().some((origin) => {
      try { return new URL(origin).origin === target.origin; } catch (_error) { return false; }
    });
  }

  async function runSearch({ apiBase, token, query, resume }) {
    if (!isAllowedApiOrigin(apiBase)) throw new DashboardError(ORIGIN_ERROR, "unsafe_origin");
    const controller = new AbortController();
    let timedOut = false;
    const timeout = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, RUN_TIMEOUT_MS);
    const body = new FormData();
    body.append("query", query);
    if (resume) body.append("resume", resume);

    try {
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      const response = await global.fetch(`${String(apiBase || "").replace(/\/$/, "")}/run`, {
        method: "POST",
        headers,
        body,
        signal: controller.signal
      });
      if (!response.ok) throw toUserError(response);
      let payload;
      try {
        payload = await response.json();
      } catch (_error) {
        throw new DashboardError("The API returned an invalid match result. Try the run again.", "invalid_response");
      }
      const run = global.TalentGraphViewModel.normalizeRunResponse(payload);
      if (run.status === "error") {
        const error = new DashboardError(run.error, "invalid_response");
        error.stage = run.stage;
        throw error;
      }
      return run;
    } catch (error) {
      if (error instanceof DashboardError) throw error;
      if (timedOut || (error && error.name === "AbortError")) {
        throw new DashboardError("The run took too long. Try again with a narrower role brief.", "timeout");
      }
      throw new DashboardError("Could not reach the TalentGraph API. Check the connection and try again.", "network");
    } finally {
      clearTimeout(timeout);
    }
  }

  async function applicationRequest({ apiBase, token, path, body }) {
    if (!isAllowedApiOrigin(apiBase)) throw new DashboardError(ORIGIN_ERROR, "unsafe_origin");
    try {
      const response = await global.fetch(`${String(apiBase || "").replace(/\/$/, "")}${path}`, {
        method: "POST",
        headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      if (!response.ok) throw toApplicationError(response);
      try {
        const payload = await response.json();
        if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("invalid payload");
        return payload;
      } catch (_error) {
        throw new DashboardError("The application workflow returned an invalid response. Try again.", "application_invalid_response");
      }
    } catch (error) {
      if (error instanceof DashboardError) throw error;
      throw new DashboardError("Could not reach the application workflow. Check the connection and try again.", "application_network");
    }
  }

  function prepareApplication({ apiBase, token, job, tailoredResume, resumePath, resumeSha256 }) {
    return applicationRequest({
      apiBase,
      token,
      path: "/applications/prepare",
      body: { job, tailored_resume: tailoredResume, resume_path: resumePath, resume_sha256: resumeSha256 }
    });
  }

  function approveApplication({ apiBase, token, proposalId }) {
    return applicationRequest({ apiBase, token, path: `/applications/${encodeURIComponent(proposalId)}/approve`, body: {} });
  }

  function cancelApplication({ apiBase, token, proposalId }) {
    return applicationRequest({ apiBase, token, path: `/applications/${encodeURIComponent(proposalId)}/cancel`, body: {} });
  }

  function sendApplication({ apiBase, token, proposalId }) {
    return applicationRequest({ apiBase, token, path: `/applications/${encodeURIComponent(proposalId)}/send`, body: { dry_run: true } });
  }

  global.TalentGraphApi = Object.freeze({ DashboardError, isAllowedApiOrigin, runSearch, prepareApplication, approveApplication, cancelApplication, sendApplication, toUserError });
})(globalThis);
