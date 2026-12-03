# Semantic RAG Migration — Indonesia Wildfire Intelligence

## Local implementation and validation — 2026-12-03

The repository already had `OllamaEmbeddings`, Qdrant persistence, NASA source validation, structure-aware chunks, and citation metadata. This implementation makes `ollama:all-minilm` the local embedding default, points local configuration at a fresh semantic NASA index, changes the ingestion CLI default to semantic embeddings and structure-title chunking, and selects three retrieved passages per question. Existing deterministic routing, ClickHouse operations, and generation model configuration were not changed. The previous hashing index and explicit legacy hashing option remain available for local comparison/rollback; production Compose and production environment examples were not changed or deployed. Thus production still requires a separately approved configuration/index switch.

An offline build fetched the four allowlisted HTTPS NASA sources and atomically published `backend/data/qdrant-semantic-migration` with **212 chunks**, `ollama:all-minilm`, 384-dimensional vectors, and `structure-title-1400-200-v1` chunking. Its manifest records source hashes, chunk count, collection, embedding identity, and build time. The existing `qdrant-local-hashing` index was retained. A semantic persistence regression test checks reopen, model compatibility, and source URL/hash/version preservation. Top-K 2, 3, and 4 were evaluated on the same 10 relevant Q01 questions; Top-K 3 was selected because Top-K 2 missed one support-term check and Top-K 4 added context without improving recall, rank, or support-term coverage.

| Q01 at Top-K 3, 10 relevant questions | Preserved hashing index | Fresh all-minilm index |
| --- | ---: | ---: |
| Source Recall@3 | 100% | 100% |
| MRR@3 | 0.767 | 0.950 |
| Required support terms present | 80% | 100% |
| Citation metadata valid | 100% | 100% |
| Mean retrieved characters | 3,845 | 3,726 |
| Retrieval p50 / p95 | 58.31 / 67.79 ms | 93.11 / 283.59 ms |

The paired result, per-question source IDs, and timing are in [`semantic_rag_migration_rebuilt_comparison_20261203.json`](../backend/evaluation/semantic_rag_migration_rebuilt_comparison_20261203.json). Two earlier comparisons with the existing semantic index at Top-K 2/3/4 are retained in adjacent evaluation JSON files. The fresh index occupied **2.1 MB** on local disk versus **2.4 MB** for the preserved hashing index. The paired benchmark process peaked at **116,961,280 bytes (~112 MiB) RSS**, a **17,731,584-byte (~17 MiB)** increase from the process's pre-evaluation high-water mark. These RSS figures exclude the external Ollama model process and do not establish capacity on the target 2-vCPU/4-GB VPS. The same index size, latency, and memory must be verified on that host before deployment.

Backend `pytest -q tests` passed with one skip. `ruff check src tests evaluation`, changed-file `ruff format --check`, and `git diff --check` passed. The comparison uses the same questions but the old and new indexes have different source snapshot hashes and chunking profiles, so the observed gain is for the **migration package**, not an isolated embedding-only effect. Support-term presence and citation metadata validate retrieved evidence pointers, not generated-answer faithfulness or manual claim-level citation quality. Unsupported questions remain governed by deterministic routing; no live generated-answer or production readiness claim is made. Production configuration, LLM choice, and deployment remain unchanged.

## Goal

Replace hashing-based NASA-documentation retrieval with semantic embedding retrieval. This is a single-system migration, not a dual-mode rollout. Improve chunking and Top-K for factual relevance and lean prompts, while preserving source traceability and the existing analytics/generation architecture.

## Decisions

- Embedding: sentence-transformers/all-MiniLM-L6-v2 (384 dimensions), subject to runtime compatibility and VPS resource checks.
- Retrieval: semantic vectors in local Qdrant for the migrated local path. Legacy hashing remains available for rollback and historical tests until a separate production cutover is authorized.
- Index: rebuild from original NASA documentation; existing hashing vectors cannot be reused. Preserve source identifiers, URLs, provenance, and citation support.
- Chunking: review document structure first; evaluate approximately 300–500 tokens with ~50-token overlap as starting candidates, not mandated settings. Respect headings and avoid splitting definitions, units, or explanatory passages.
- Top-K: evaluate 2, 3, and 4; choose the smallest setting that reliably supplies enough evidence. Deduplicate overlapping or near-identical passages before prompt assembly.
- Router: keep deterministic LangGraph routing; no LLM routing or SQL generation.
- Generation: keep Ollama qwen2.5:0.5b; do not change model or infrastructure unnecessarily.
- Baseline comparison: the later implementation request explicitly required a paired hashing-versus-semantic benchmark; the local results above supersede this earlier instruction.
- No production switch until checks pass: migration can replace the old collection, but preserve a safe backup/rollback path during deployment.

## Implementation plan

1. Inspect existing ingestion, chunking, Qdrant schema, retrieval, citations, tests, deployment and agent instructions. Record relevant files and existing behavior.
2. Implement a single semantic embedding service with model loaded once per process, preferably lazily on RAG requests. Ensure indexing and query encoding use identical model/version and normalization.
3. Improve chunking based on document headings and meaning boundaries. Keep document metadata and stable chunk-to-source mapping. Avoid unnecessary repeated text and excessive overlap.
4. Rebuild the Qdrant collection with 384-dimensional vectors and the matching distance metric. Use a safe rebuild process (temporary collection or snapshot, then cutover) so failed indexing cannot leave production without a working index. After verified cutover, remove obsolete hashing data/code/config.
5. Retrieve semantic matches, filter obviously weak/empty evidence where appropriate, deduplicate, and enforce a compact context budget. Keep citation metadata attached to each returned chunk.
6. Tune Top-K using a small fixed set of factual and paraphrased questions, including FRP, VIIRS confidence, MODIS, and unsupported questions. Validate correct supporting evidence, faithful citations, and refusal when evidence is insufficient.
7. Test ingestion repeatability, embedding dimensions, empty index behavior, Qdrant unavailability, citation integrity, analytics routing isolation, and API response compatibility.
8. Measure semantic embedding load/inference time, Qdrant retrieval, prompt tokens, end-to-end latency, peak RAM and CPU on the VPS. Avoid repeated full benchmarks; use a focused verification pass.
9. Run existing test suite and deployment safety checks. Do not deploy until explicitly approved. Provide concise results and rollback instructions.

## Acceptance criteria

- Hashing-based retrieval is no longer part of the intended runtime path.
- Relevant NASA evidence is retrieved for core definitions and paraphrases; citations refer to the actual retrieved sources.
- Unsupported questions are not answered using invented evidence.
- Analytics questions still use the existing read-only ClickHouse path.
- RAG responses remain compatible with the existing frontend and API contracts.
- Resource usage fits the existing 4-vCPU/4-GB VPS without destabilizing Ollama or ClickHouse.
- Reindexing is reproducible, with documented model version and chunking parameters.
- Failed index builds or deployments can be rolled back safely.

## Agent ownership and skill

Owner: existing Backend Engineer spawned agent, coordinating with Data Engineer only if ingestion/data contracts require changes.

Recommendation: add a focused rag-retrieval skill to the existing agent rather than spawning another agent. It should define:

- Semantic embedding model lifecycle and reproducible indexing.
- Source-aware chunking, overlap, and context-budget practices.
- Qdrant collection schemas, rebuilds, and failure recovery.
- Retrieval relevance and citation-grounding tests.
- VPS CPU/RAM and latency constraints.

Keep the skill short, scoped to RAG, and defer to the repository's existing AGENTS.md and project instructions.

## One-shot Codex prompt

> Read SEMANTIC_RAG_MIGRATION.md and the repository's existing AGENTS.md/agent skills. Implement the semantic-only RAG migration in a focused change. Improve chunking and Top-K as described, rebuild the NASA Qdrant index safely, preserve citations, and remove obsolete hashing retrieval. Do not add a hashing/semantic toggle or run hashing-versus-semantic comparisons. Keep deterministic routing, ClickHouse analytics, Ollama model, and public API contracts unchanged. Add focused tests and measure VPS resource impact. Do not deploy without my approval. Report changed files, selected chunking/Top-K, tests, resource measurements, and rollback procedure concisely.
