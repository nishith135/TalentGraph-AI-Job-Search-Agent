(function (global) {
  "use strict";

  const RUN_TIMEOUT_MS = 30000;
  const PUBLIC_ERRORS = Object.freeze({
    401: "Authentication is required. Add a local access token in Connection.",
    422: "The role brief or resume could not be validated. Check the inputs and try again.",
    500: "The job search could not be completed. Try again."
  });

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

  async function runSearch({ apiBase, token, query, resume }) {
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
      if (run.status === "error") throw new DashboardError(run.error, "invalid_response");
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

  global.TalentGraphApi = Object.freeze({ DashboardError, runSearch, toUserError });
})(globalThis);
