# Local integrated Gemma 3 270M result — 2026-12-03

**Local migration implemented.** `local_integrated` now requires `gemma3:270m`; the ignored local `backend/.env` selects it. Qwen 2.5 0.5B remains installed for rollback. Production Compose and deployment configuration were not changed. The static ClickHouse catalog, deterministic and guarded all-minilm routing, persistent Qdrant NASA index, Top-K 3, NASA source validation, and strict source-backed answer fallback remain in place.

The Gemma Ollama request uses temperature 0, at most 192 generated tokens, a 2,048-token context, 60-second keep-alive, and a JSON schema whose citation-number enum is derived from the supplied passages. Citation validation still rejects unknown numbers. The first live Gemma run (`local_integrated_api_gemma3_270m_20261203_v1.json`) returned a partial combined answer because Gemma generated citation `-1`; the raw invalid citation was not accepted. The constrained schema fixed that compatibility issue in the second run (`local_integrated_api_gemma3_270m_20261203_v2.json`). The source-backed postprocessor continues to replace incomplete or unsupported model prose with a complete sentence copied from validated NASA evidence.

## Same ten integrated API questions

| Measure | Latest Qwen 0.5B baseline | Gemma 3 270M final |
| --- | ---: | ---: |
| HTTP 200 responses | 10/10 | 10/10 |
| Analytics reference parity and expected read-only operations | 6/6 | 6/6 |
| Complete tested RAG/combined answers | 3/3 | 3/3 |
| Documentation claims found verbatim in cited NASA passages | 3/3 | 3/3 |
| End-to-end p50 / p95 | 0.179 / 6.894 s | 0.149 / 4.402 s |
| Generation p50 / p95 across three cases | 3.150 / 6.779 s | 2.387 / 4.315 s |
| Python peak RSS | 153,604,096 bytes | 152,047,616 bytes |

The baseline is `local_integrated_api_20261203_correctness_v2.json`; the Gemma result is the final v2 artifact above. Both used the same ten API questions, ClickHouse reference values, NASA index, and routing. The model-specific context and citation schema differ by design. These are separate sequential local runs, not a blinded or target-VPS paired benchmark. The reported p95 is the maximum of only ten requests, so it is sensitive to warm-model and host load effects.

The final Gemma API returned the independently checked Riau September 2023 values of **687 detections**, **6.685851522690171 MW mean FRP**, and **14 high-confidence detections**. English FRP, Indonesian VIIRS confidence, and combined confidence answers each cited one approved NASA passage. An additional read-only retrieval check confirmed that each documentation claim was a verbatim substring of the passage identified by both chunk ID and URL. Clarification and unsupported questions made no analytics call. All per-case route, operation, numerical, citation-URL, and safety checks in the API artifact passed.

Ollama `/api/ps` reported **324,104,355 bytes** loaded for Gemma and **49,387,928 bytes** for all-minilm (about 373 MB combined model sizes). The prior Qwen integration report recorded **486,067,403 bytes** for loaded Qwen and the same all-minilm size (about 535 MB combined). These are Ollama model-load values, not total Ollama process peak RSS. Python CPU time was **1.01 s** for the final Gemma run versus **1.09 s** in the Qwen baseline; they exclude Ollama and ClickHouse CPU. The 2-vCPU/4-GB VPS memory, CPU, and swap gate remains unmeasured.

Backend `pytest -q` passed with one existing skip. Ruff `check .`, changed-file format checks, and `git diff --check` passed. Regression tests cover Gemma request bounds, keep-alive, valid citation-number schema, and rejection of invalid citations. The previous Qwen model remains available and its private hashing profile was not changed.

**Remaining limitations:** These three source-backed answers do not establish broad Gemma answer quality; the earlier seven-case raw-generation evaluation favored Qwen before the source-backed postprocessor. The combined case failed in the first Gemma run and was corrected only after constraining citation decoding. The full routing release gates, independent holdout review, history-dependent behavior, and target-VPS resource measurements remain open. The local model switch is complete; this report does not authorize production deployment.
