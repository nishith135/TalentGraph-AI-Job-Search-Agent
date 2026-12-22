(function (global) {
  "use strict";

  const STATES = new Set(["idle", "loading", "empty", "ready", "error"]);

  function createWorkflowState(initial) {
    const seed = initial || {};
    const state = {
      status: STATES.has(seed.status) ? seed.status : "idle",
      run: seed.run || null,
      error: seed.error || null,
      query: seed.query || ""
    };

    return Object.freeze({
      ...state,
      name: state.status,
      transition(event) {
        const action = event || {};
        switch (action.type) {
          case "submit":
            return createWorkflowState({ status: "loading", query: action.query || "" });
          case "success":
          case "empty":
          case "resolve":
            if (!action.run || !STATES.has(action.run.status) || !["ready", "empty"].includes(action.run.status)) {
              return createWorkflowState({ status: "error", query: state.query, error: "The API returned an invalid match result." });
            }
            return createWorkflowState({ status: action.run.status, query: state.query, run: action.run });
          case "error":
          case "fail":
            return createWorkflowState({ status: "error", query: state.query, error: action.error || "The job search could not be completed." });
          case "reset":
            return createWorkflowState();
          default:
            return createWorkflowState(state);
        }
      }
    });
  }

  global.TalentGraphWorkflow = Object.freeze({ createWorkflowState });
})(globalThis);
