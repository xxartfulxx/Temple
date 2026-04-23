# Fairness Checklist

Publication run: `20260423-032041`  
Publication mode: `true`  
Benchmark mode: `whole-pipeline-comparison`

This checklist answers the publication question directly: are the benchmark conditions fixed, auditable, and honest enough to publish as a whole-pipeline comparison?

| Rule | Status | Notes |
| --- | --- | --- |
| Same question set | PASS | Both pipelines used the same frozen `1000` questions in the same corpus/question order. The frozen question-set identifier is `6a752cdc882a8dd8e9f4b06306201c94a8e1c7455737ae33238561eaf3037147`. |
| Same source corpus | PASS | Both pipelines used the same frozen `50` source corpus files from `/home/debbi/projects/temple/proof/corpora/`, verified against `/home/debbi/projects/temple/proof/publication_freeze.json`. |
| Comparison target declared honestly | PASS | This is explicitly a `whole-pipeline-comparison`, not an equal-budget retrieval ablation. Internal retrieval/index behavior may differ by method and is disclosed in `/home/debbi/projects/temple/proof/BENCHMARK_AUDIT.md`. |
| Retrieval settings fixed before publication run | PASS | Each pipeline kept its own fixed retrieval/indexing method for the entire publication run. No per-run tuning was applied after the freeze. |
| Same model settings | PASS | Both pipelines used `gemma2:2b`, `temperature=0`, `context_limit=4096`, `timeout_seconds=120`, and `max_attempts=3`. |
| Same stopping rules | PASS | Both pipelines received the same retry budget and the same success/failure handling. |
| Timing fairness | PASS | Timing now includes corpus ingest for every corpus and query execution for every attempt. Unmeasured setup is limited to one shared warmup call plus output/report writing. |
| Order bias control | PASS | One unmeasured warmup call runs before timing, then pipeline order alternates by corpus index to avoid a fixed first/second advantage. |
| Scoring rules shared | PASS | Both pipelines use the same parsing, normalization, exact-match logic, and failure handling documented in `/home/debbi/projects/temple/proof/SCORING_RULES.md`. |
| No dropped failures | PASS | All outputs, including `UNKNOWN`, wrong answers, and malformed/empty answers, are logged and scored. The publication run produced `2000` per-question audit rows: one row per question per pipeline. |
| No manual cleanup | PASS | There is no manual answer editing. Only the shared automated parser/normalizer is applied before exact-match scoring. |
| Audit trail persisted | PASS | Raw output, normalized output, retrieved context, full prompt, score result, and timing components are stored in `/home/debbi/projects/temple/proof/results/20260423-032041/per_question_logs.jsonl`. |
| Reproducibility metadata persisted | PASS | The publication run metadata is stored in `/home/debbi/projects/temple/proof/results/20260423-032041/RUN_METADATA.json` and mirrored in `/home/debbi/projects/temple/proof/RUN_METADATA.json`. |
| Corpus and question freeze enforced | PASS | Publication mode checks the current corpus manifest against `/home/debbi/projects/temple/proof/publication_freeze.json` before the benchmark runs. |
| Temple-only derived context disclosed | PASS | Temple's section summaries and structure-aware retrieval are not hidden. They are part of the declared whole-pipeline method difference and are documented in `/home/debbi/projects/temple/proof/BENCHMARK_AUDIT.md`. |
| Rerun readiness | PASS | The benchmark can be rerun from scratch with the frozen corpus/question set and the same publication mode command documented in `/home/debbi/projects/temple/proof/BENCHMARK_AUDIT.md`. |

Verdict for this checklist: `PASS`
