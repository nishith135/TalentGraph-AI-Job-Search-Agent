(function (global) {
  "use strict";

  const SAFE_ERROR = "The API returned an invalid match result. Try the run again.";
  const STAGES = new Set(["brief", "retrieve", "match", "tailor", "review"]);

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

  function normalizedKey(value) {
    return String(value).trim().toLocaleLowerCase().replace(/[^a-z0-9]+/g, "");
  }

  function normalizeMatch(match, index) {
    if (!isRecord(match)) throw new Error("Each match must be an object.");

    const id = requiredText(match.job_id ?? match.id, "job_id");
    const title = requiredText(match.title ?? match.job_title, "title");
    const company = text(match.company || match.employer, "Unspecified company");
    const matchedSkills = list(match.skills_matched ?? match.matched_skills, "skills_matched");
    const missingSkills = list(match.skills_missing ?? match.missing_skills, "skills_missing");
    return {
      id,
      title,
      company,
      source: text(match.source || match.provider, "API result"),
      score: match.match_score === undefined || match.match_score === null ? "—" : String(match.match_score),
      label: "API result",
      summary: text(match.summary || match.reason, "Matched by the TalentGraph pipeline."),
      evidence: matchedSkills.map((skill) => [skill, "present"]),
      gaps: missingSkills.map((skill) => [skill, "role mention"]),
      job: { ...match, id: match.id ?? id, job_id: match.job_id ?? id, title, company }
    };
  }

  function normalizeRunResponse(payload) {
    try {
      if (!isRecord(payload)) throw new Error("The API response must be an object.");
      const stage = typeof payload.stage === "string" && STAGES.has(payload.stage) ? payload.stage : null;
      if (payload.status !== undefined && payload.status !== "success") {
        return { status: "error", matches: [], tailoredResumes: [], error: SAFE_ERROR, stage };
      }
      if (payload.matches !== undefined && !Array.isArray(payload.matches)) {
        throw new Error("matches must be an array.");
      }
      const matches = (payload.matches || []).map(normalizeMatch);
      const tailored = payload.tailored_resumes === undefined ? [] : payload.tailored_resumes;
      if (!Array.isArray(tailored)) throw new Error("tailored_resumes must be an array.");
      const tailoredJobIds = new Set();
      const tailoredResumes = tailored.map((item) => {
        const hasJobId = isRecord(item) && (item.job_id !== undefined || item.id !== undefined);
        const jobId = hasJobId ? item.job_id ?? item.id : null;
        if (!isRecord(item) || typeof item.job_title !== "string" || !item.job_title.trim() || typeof item.company !== "string" || !item.company.trim() || typeof item.tailored_summary !== "string" || !item.tailored_summary.trim() || !Array.isArray(item.tailored_bullets) || !item.tailored_bullets.length || !item.tailored_bullets.every((bullet) => typeof bullet === "string" && bullet.trim()) || !Array.isArray(item.skill_gaps) || !item.skill_gaps.every((gap) => typeof gap === "string" && gap.trim()) || (hasJobId && ((typeof jobId !== "string" && typeof jobId !== "number") || !String(jobId).trim()))) throw new Error("Invalid tailored resume.");
        const match = hasJobId
          ? matches.find((role) => normalizedKey(role.id) === normalizedKey(jobId))
          : (() => {
            const candidates = matches.filter((role) => normalizedKey(role.title) === normalizedKey(item.job_title) && normalizedKey(role.company) === normalizedKey(item.company));
            return candidates.length === 1 ? candidates[0] : null;
          })();
        if (!match) throw new Error("Tailored resume does not match a returned job.");
        if (tailoredJobIds.has(match.id)) throw new Error("Duplicate tailored resume.");
        tailoredJobIds.add(match.id);
        return { jobId: match.id, jobTitle: item.job_title, company: item.company, summary: item.tailored_summary, bullets: item.tailored_bullets, gaps: item.skill_gaps };
      });
      const result = {
        status: matches.length ? "ready" : "empty",
        matches,
        tailoredResumes,
        error: null
      };
      if (typeof payload.resume_ref === "string" && payload.resume_ref.trim()) result.resumeRef = payload.resume_ref;
      if (typeof payload.resume_sha256 === "string" && payload.resume_sha256.trim()) result.resumeSha256 = payload.resume_sha256;
      return result;
    } catch (_error) {
      return { status: "error", matches: [], tailoredResumes: [], error: SAFE_ERROR, stage: null };
    }
  }

  global.TalentGraphViewModel = Object.freeze({ normalizeRunResponse });
})(globalThis);
