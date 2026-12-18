# Graph Report - talentgraph  (2026-12-18)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 189 nodes · 367 edges · 11 communities (5 shown, 6 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 15 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `81d02a72`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- database.py
- graph.py
- gap_analysis.py
- env
- steps
- JobExtraction
- harness.py
- main.py
- embed_jobs.py

## God Nodes (most connected - your core abstractions)
1. `TalentGraphState` - 18 edges
2. `get_tracer()` - 18 edges
3. `build_graph()` - 15 edges
4. `extract()` - 9 edges
5. `tailoring_agent()` - 9 edges
6. `extract_resume_skills()` - 9 edges
7. `extract_skills_keyword_matching()` - 8 edges
8. `env` - 8 edges
9. `JobExtraction` - 7 edges
10. `intake_agent()` - 7 edges

## Surprising Connections (you probably didn't know these)
- `extract_resume_skills()` --calls--> `extract_skills_keyword_matching()`  [EXTRACTED]
  retrieval/gap_analysis.py → extraction/skill_extractor.py
- `run_eval_harness()` --calls--> `build_graph()`  [EXTRACTED]
  eval/harness.py → agents/graph.py
- `run()` --calls--> `get_tracer()`  [EXTRACTED]
  api/main.py → agents/tracer.py
- `analysis_agent()` --uses--> `TalentGraphState`  [INFERRED]
  agents/analysis_agent.py → agents/state.py
- `run_pipeline()` --calls--> `extract()`  [EXTRACTED]
  pipeline.py → extraction/extractor.py

## Import Cycles
- None detected.

## Communities (11 total, 6 thin omitted)

### Community 0 - "database.py"
Cohesion: 0.11
Nodes (9): extract(), extract_skills_keyword_matching(), save_extraction(), update_posting_seniority(), update_posting_skills(), upsert_posting(), fetch_and_store_jobs(), normalize_posting() (+1 more)

### Community 1 - "graph.py"
Cohesion: 0.15
Nodes (15): main(), critique_agent(), _loosen_filters(), should_retry(), build_graph(), intake_agent(), response_agent(), _apply_filters() (+7 more)

### Community 2 - "gap_analysis.py"
Cohesion: 0.12
Nodes (10): analysis_agent(), extract_resume_skills(), extract_skills_section(), load_resume_text(), run_gap_analysis(), hybrid_search(), run_retrieval_pipeline(), load_resume() (+2 more)

### Community 3 - "env"
Cohesion: 0.08
Nodes (23): ADZUNA_API_KEY, ADZUNA_APP_ID, LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, SUPABASE_KEY, SUPABASE_URL, runs-on (+15 more)

### Community 4 - "steps"
Cohesion: 0.10
Nodes (19): ADZUNA_API_KEY, ADZUNA_APP_ID, SUPABASE_KEY, SUPABASE_URL, runs-on, steps, jobs, ingest (+11 more)

## Knowledge Gaps
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JobExtraction` connect `JobExtraction` to `database.py`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `TalentGraphState` (e.g. with `analysis_agent()` and `critique_agent()`) actually correct?**
  _`TalentGraphState` has 8 INFERRED edges - model-reasoned connections that need verification._
- **Should `database.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11153846153846154 - nodes in this community are weakly interconnected._
- **Why does `build_graph()` connect `graph.py` to `gap_analysis.py`, `harness.py`, `main.py`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `build_graph()` (e.g. with `analysis_agent()` and `critique_agent()`) actually correct?**
  _`build_graph()` has 8 INFERRED edges - model-reasoned connections that need verification._
- **Should `gap_analysis.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11822660098522167 - nodes in this community are weakly interconnected._
- **Why does `get_tracer()` connect `graph.py` to `gap_analysis.py`, `main.py`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._