(function (global) {
  "use strict";

  const STATES = new Set(["idle", "loading", "empty", "ready", "error"]);

  function createWorkflowState(initial) {
    const seed = initial || {};
    const state = {
      status: STATES.has(seed.status) ? seed.status : "idle",
      run: seed.run || null,
      error: seed.error || null,
      stage: seed.stage || null,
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
            return createWorkflowState({ status: "error", query: state.query, error: action.error || "The job search could not be completed.", stage: action.stage || null });
          case "reset":
            return createWorkflowState();
          default:
            return createWorkflowState(state);
        }
      }
    });
  }

  function getActivityStages(workflow, context) {
    const state = workflow || createWorkflowState();
    const details = context || {};
    const hasBrief = Boolean(state.query && state.query.trim());
    const isLive = details.mode === "live";
    const hasMatches = Array.isArray(details.matches) && details.matches.length > 0;
    const hasTailored = Array.isArray(details.tailoredResumes) && details.tailoredResumes.length > 0;
    const stages = [
      { id: "brief", label: "Brief", detail: hasBrief ? "Role brief captured" : "Waiting for a role brief", status: hasBrief ? "complete" : "idle" },
      { id: "retrieve", label: "Retrieve", detail: "Waiting for the live run", status: "idle" },
      { id: "match", label: "Match", detail: "Waiting for returned roles", status: "idle" },
      { id: "tailor", label: "Tailor", detail: "Waiting for returned draft", status: "idle" },
      { id: "review", label: "Review", detail: "Review stays in the selected-role panel", status: "idle" }
    ];

    if (!isLive && state.status === "idle") return stages;
    if (state.status === "loading") {
      stages[1] = { id: "retrieve", label: "Retrieve", detail: "Retrieving roles from the current run", status: "loading" };
      return stages;
    }
    if (state.status === "error") {
      const failedStage = stages.find((stage) => stage.id === state.stage);
      if (failedStage) {
        const index = stages.indexOf(failedStage);
        stages[index] = { ...failedStage, detail: state.error || "The current run failed at this stage", status: "error" };
      }
      return stages;
    }
    if (isLive && ["ready", "empty"].includes(state.status)) {
      stages[1] = { id: "retrieve", label: "Retrieve", detail: "Roles returned by the current run", status: "complete" };
      stages[2] = { id: "match", label: "Match", detail: hasMatches ? "Role evidence is ready to inspect" : "The run returned no matched roles", status: "complete" };
      stages[3] = hasTailored
        ? { id: "tailor", label: "Tailor", detail: "Tailored draft returned for review", status: "complete" }
        : { id: "tailor", label: "Tailor", detail: "No tailored draft returned by this run", status: "idle" };
      stages[4] = hasTailored
        ? { id: "review", label: "Review", detail: "Review the returned draft in the selected-role panel", status: "complete" }
        : stages[4];
    }
    return stages;
  }

  global.TalentGraphWorkflow = Object.freeze({ createWorkflowState, getActivityStages });
})(globalThis);
