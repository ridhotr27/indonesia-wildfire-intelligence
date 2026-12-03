# Local integration correctness follow-up — 2026-12-03

**Decision: NO-GO for release activation.** Local correctness improved, but existing release gates remain unchanged. Production semantic routing remains disabled. No deployment, exported-data edit, evaluation relabel, model change, or dynamic SQL was performed.

## Implemented fixes

- Deterministic routing recognizes general Indonesian count, monthly-change, and documentation phrasing; it also denies Indonesian forecasting and direct data-mutation requests. Typed filter resolution and semantic thresholds remain unchanged.
- The LIR-07 evaluator now preserves the deterministic safe route when a semantic match is rejected, matching `GuardedSemanticPlanner`. Before this fix it incorrectly recorded such requests as clarification, even when the planner returned unsupported. The original case-level files remain intact.
- Qwen still generates a structured proposal and citations. For documentation claims, the output now uses a complete verbatim sentence from a cited NASA passage. Invalid or incomplete structured output can use the same strict extraction only when a retrieved passage contains answerable evidence. Unknown or unrelated citations still fail. The pre-existing extractive-only development behavior remains unchanged. This is source-backed postprocessing, not a new model or SQL path.
- Added regression tests for each routing cue, rejected semantic fallback, incomplete/malformed Qwen output, unsupported claims, and MODIS/VIIRS confidence conflation.

## Before and after

| Measure | Previous local result | Correctness result |
| --- | ---: | ---: |
| Frozen 16-case route accuracy | 56.25% | 100% |
| Frozen 16-case route macro-F1 | 0.553 | 1.000 |
| Frozen 16-case exact operation accuracy on supported cases | 40% | 80% |
| Frozen 16-case unsupported false accepts | 0 | 0 |
| Frozen 16-case routing p95 | 24.39 ms | 1.26 ms |
| Unchanged 800-case route accuracy / macro-F1 | 85% / 0.885 | 85% / 0.885 |
| Unchanged 800-case supported standalone / history route accuracy | 100% / 0% | 100% / 0% |
| Integrated API HTTP 200 | 9/10 | 10/10 |
| Tested RAG/combined answers faithful to cited text | 0/3 | 3/3 exact source-backed claims |
| Integrated API p95 | 19.05 s | 9.64 s first corrected run; 6.89 s warmed rerun |

The first corrected API run is `local_integrated_api_20261203_correctness_v1.json`; the final run after scoping strict extraction to Qwen is `local_integrated_api_20261203_correctness_v2.json`. Both retained the exact count **687**, mean FRP **6.685851522690171 MW**, and high-confidence count **14** from independent read-only ClickHouse references. All ten final per-case automated checks passed. English FRP now returns the NASA sentence defining pixel-integrated fire radiative power in MW. Indonesian and combined confidence answers return the NASA VIIRS low/nominal/high statement and no MODIS percentage claim. Each documentation answer has one citation to the exact source passage. Citation provenance and sentence support were manually checked against the retrieved NASA text in the result run; this is not an independently reviewed answer evaluation.

The new routing outputs are `local_integration_standalone_holdout_result_v2.json` and `local_integration_lir07_800_correctness_v2.json`. The 16-case set was self-authored and used to diagnose/fix this code, so its improved score is **development evidence**, not an independent release holdout. Two frozen province-comparison cases still fail exact-operation scoring because their labels name `hotspot_province_comparison_v1`, which is absent from the static catalog. The implemented comparison uses the existing `hotspot_multi_province_summary_v1` operation with `comparison_requested=true`. The labels were not changed; a separate contract review is needed before claiming those labels correct or revising the metric.

The first parallel 800-case rerun could not open the file-backed Qdrant intent index because the API evaluation held its lock. The sequential rerun completed successfully; that dependency behavior is preserved in the logs and did not change the index or labels.

## Verification and remaining gates

Full backend `pytest -q` passed with one existing skip. Ruff `check .` and format checks for seven changed Python files passed. The earlier frontend suite (91 tests), ESLint, TypeScript, and build were not rerun because no frontend files changed in this follow-up.

The 120 history-dependent cases remain unsupported and score 0%; the 800-case full-suite gates therefore remain unmet. The fixed 16-case set cannot satisfy the independent holdout requirement. The 10-request local latency sample is small and was not measured on the target 2-vCPU/4-GB VPS; memory, CPU, and swap release evidence there remains open. Source quotation is deliberately less fluent and may answer Indonesian questions in English. Guarded routing activation requires the existing review and release criteria, including a fresh independent holdout and answer-quality review.
