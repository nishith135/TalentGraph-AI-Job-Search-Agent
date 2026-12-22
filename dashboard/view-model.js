(function (global) {
  "use strict";

  const SAFE_ERROR = "The API returned an invalid match result. Try the run again.";

  function isRecord(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function text(value, fallback) {
    return value === undefined || value === null || value === "" ? fallback : String(value);
  }

  function requiredText(value, fieldName) {
    if ((typeof value !== "string" && typeof value !== "number") || String(value).trim() === "") {
      throw new Error(`${fieldName} is required.`);
    }
    return String(value);
  }

  function list(value, fieldName) {
    if (value === undefined || value === null) return [];
    if (!Array.isArray(value) || value.some((item) => typeof item !== "string" && typeof item !== "number")) {
      throw new Error(`${fieldName} must be an array of text values.`);
    }
    return value.map(String);
  }

  function normalizeMatch(match, index) {
    if (!isRecord(match)) throw new Error("Each match must be an object.");

    const id = requiredText(match.job_id ?? match.id, "job_id");
    const title = requiredText(match.title ?? match.job_title, "title");
    const matchedSkills = list(match.skills_matched ?? match.matched_skills, "skills_matched");
    const missingSkills = list(match.skills_missing ?? match.missing_skills, "skills_missing");
    return {
      id,
      title,
      company: text(match.company || match.employer, "Unspecified company"),
      source: text(match.source || match.provider, "API result"),
      score: match.match_score === undefined || match.match_score === null ? "—" : String(match.match_score),
      label: "API result",
      summary: text(match.summary || match.reason, "Matched by the TalentGraph pipeline."),
      evidence: matchedSkills.map((skill) => [skill, "present"]),
      gaps: missingSkills.map((skill) => [skill, "role mention"])
    };
  }

  function normalizeRunResponse(payload) {
    try {
      if (!isRecord(payload)) throw new Error("The API response must be an object.");
      if (payload.status !== undefined && payload.status !== "success") {
        throw new Error("The API returned a non-success status.");
      }
      if (payload.matches !== undefined && !Array.isArray(payload.matches)) {
        throw new Error("matches must be an array.");
      }
      const matches = (payload.matches || []).map(normalizeMatch);
      return {
        status: matches.length ? "ready" : "empty",
        matches,
        error: null
      };
    } catch (_error) {
      return { status: "error", matches: [], error: SAFE_ERROR };
    }
  }

  global.TalentGraphViewModel = Object.freeze({ normalizeRunResponse });
})(globalThis);
