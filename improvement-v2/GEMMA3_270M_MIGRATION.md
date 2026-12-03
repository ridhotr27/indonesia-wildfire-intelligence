# Gemma 3 270M Migration — Indonesia Wildfire Intelligence

## Goal

Replace the existing Ollama Qwen 2.5 0.5B generation model with the official Ollama `gemma3:270m` model. Keep the implementation minimal and avoid unrelated refactoring.

## Requirements

1. Inspect the current Ollama configuration, FastAPI integration, Docker deployment, prompts, and tests before making changes.
2. Use the official Ollama `gemma3:270m` model with an appropriate quantization.
3. Preserve the existing LangGraph routing, ClickHouse analytics, Qdrant retrieval, NASA documentation, and citation behavior.
4. Optimize inference for a shared 2-vCPU, 4-GB RAM VPS:
   - Keep context as small as practical, initially targeting 2,048 tokens.
   - Limit generated output to approximately 128–192 tokens.
   - Allow only one concurrent generation.
   - Preserve the existing 60-second keep-alive unless evidence supports changing it.
   - Do not increase existing CPU or memory limits.
5. Update model configuration, startup/pull behavior, and relevant tests. Do not introduce another LLM or inference service.
6. Test factual correctness, unsupported-answer handling, citations, response latency, CPU usage, and peak memory consumption.
7. Ensure Gemma follows the existing evidence-grounding and citation requirements. Do not fabricate citations.
8. Compare against the existing Qwen latency measurements where comparable, without running an extensive benchmark.
9. Keep the existing Qwen model available for rollback until Gemma is validated.
10. Do not deploy to production or remove the previous model without explicit approval.

## Report

- Files changed.
- Tests passed and failed.
- Gemma response quality.
- Latency and memory usage.
- Whether Gemma is suitable for production on the 2-vCPU VPS.
- Blockers or recommended adjustments.

## Approval gate

This document records the requested migration. Implementation and local validation may proceed separately; production deployment and removal of Qwen require explicit approval.

## Local paired evaluation — 2026-12-03

Implemented an executable, reproducible evaluation in [`run_gemma3_270m_migration.py`](../backend/evaluation/run_gemma3_270m_migration.py) and an invariant regression test. Pulled `qwen2.5:0.5b` and official Ollama `gemma3:270m` locally; the existing `qwen2.5:1.5b` installation was left intact. No application model setting, prompt, routing, retrieval, ClickHouse query, or production configuration was changed. The current application default is `qwen2.5:1.5b`; the private bounded profile names `qwen2.5:0.5b`. This assessment compares the latter against Gemma as requested, and does not evaluate Qwen 1.5B.

The evaluator retrieved NASA passages once from the local `all-minilm` Qdrant index and froze the same three passage texts and IDs for both models. It used the existing `OllamaAnswerGenerator` prompt and structured citation validator with temperature 0, `num_predict=192`, `num_ctx=2048`, and 60-second keep-alive. Seven documentation/combined cases generated answers; two analytics-only and two unsupported cases made zero generation calls for both models. All 11 deterministic routes matched the Q01 labels. Raw answers, frozen evidence, errors, citations, and timings are preserved in [`gemma3_270m_paired_generation_20261203.json`](../backend/evaluation/gemma3_270m_paired_generation_20261203.json).

| Measure | Qwen 2.5 0.5B | Gemma 3 270M |
| --- | ---: | ---: |
| Accepted structured answers / 7 | 6 | 5 |
| Correct answers / 7, manual evidence review | 3 | 1 |
| Fully faithful answers / 7, manual evidence review | 3 | 1 |
| Valid citation IDs / 7 | 6 | 5 |
| Analytics / unsupported generation calls | 0 / 0 | 0 / 0 |
| Generation p50 / p95 | 13.86 / 19.13 s | 5.34 / 7.76 s |
| Mean generated tokens | 126.6 | 58.0 |
| Ollama reported loaded model bytes | 458,804,427 | 324,104,355 |

The per-case correctness and claim-support judgments are recorded in [`gemma3_270m_manual_review_20261203.json`](../backend/evaluation/gemma3_270m_manual_review_20261203.json). Qwen correctly answered VIIRS confidence, 375 m resolution, and the combined confidence explanation; it gave a wrong FIRMS launch/status claim and an irrelevant day/night answer, and one combined answer failed JSON validation. Gemma gave an incomplete FRP answer, missed 375 m resolution, failed two structured/citation checks, and answered the combined FRP question with unrelated missed-fire prose. Its confidence answer added a geographic claim absent from its cited chunks. The review is local and unblinded, with seven generation cases; it is not a broad production quality estimate.

The Python evaluator peaked at 120,582,144 bytes (~115 MiB) RSS. Ollama's `/api/ps` reported approximately 459 MB loaded for Qwen and 324 MB for Gemma, with zero VRAM bytes on this host. These are model-load estimates, not total Ollama working-set or shared-VPS peak RSS; the complete 2-vCPU/4-GB envelope remains unverified. Gemma's speed and smaller model load do not compensate for its lower factual and citation performance in this paired run. Backend `pytest -q tests` passed with one skip; `ruff check src tests evaluation`, changed-file `ruff format --check`, and `git diff --check` passed.

**Recommendation: KEEP QWEN.** Do not switch the generation model to Gemma on this evidence. Qwen itself passed only three of seven strict quality cases, so this is a relative model choice, not a production release approval. Both models remain installed locally; nothing was deployed or removed.

## Explicit local migration decision and implementation — 2026-12-03

The user subsequently explicitly directed a **local switch to Gemma**. This supersedes the earlier model recommendation for the `local_integrated` development profile; it does not revise the earlier paired-evaluation results or authorize production deployment. The local profile now pins `gemma3:270m`, uses a 2,048-token context and 60-second keep-alive, and constrains structured citation numbers to supplied passages. Qwen remains installed for rollback. The existing source-backed answer postprocessor and unknown-citation rejection remain active.

The first Gemma API run returned a partial combined response because the model emitted citation `-1`; that failure is preserved. After constraining citation decoding, the second ten-case API run returned **10/10 HTTP 200**, **6/6 exact analytics parity**, and **3/3 source-backed, citation-matched documentation claims**. End-to-end p95 was **4.40 s** and generation p95 **4.315 s**, versus **6.89 s** and **6.779 s** in the latest integrated Qwen baseline. Ollama reported **324 MB** of loaded Gemma model size versus **486 MB** in the prior Qwen run; these are not total process RSS. Full backend tests passed with one existing skip and Ruff passed. Case-level outputs, exact values, commands, and limitations are recorded in [`LOCAL_INTEGRATED_GEMMA3_270M_RESULT_20261203.md`](../backend/evaluation/LOCAL_INTEGRATED_GEMMA3_270M_RESULT_20261203.md).

The local migration is implemented. Production activation remains separate because the existing independent routing holdout, history-dependent capability/criteria decision, and target-VPS resource gates are open.
