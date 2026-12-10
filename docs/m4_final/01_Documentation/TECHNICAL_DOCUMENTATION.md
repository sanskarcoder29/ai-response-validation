# Technical Documentation

**Project:** Development of AI Response Validation System with Hallucination Detection Assistance
**Prepared:** 10 December 2026
**Implementation snapshot:** Source archive inspected after the PDF flagged-claim text mapping fix (V2).

## 1. Purpose and scope

This document describes the implemented system rather than the original M1 prototype proposal. It is intended for project reviewers, maintainers, and the final demonstration operator. It covers architecture, implementation modules, evaluation methodology, data contracts, API endpoints, storage, retrieval, dashboard metrics, PDF generation, setup, tests, known limitations, and handover.

## 2. Product behaviour

The platform evaluates an AI-generated response against a question and reference context. It provides four separate dimensions:

1. Relevance — does the response answer the question and requested scope?
2. Factual Accuracy — are factual claims correct against the supplied reference and evidence?
3. Hallucination Safety — are claims supported, contradicted, or insufficiently supported by candidate evidence?
4. Completeness — are the requested sub-requirements covered?

The four scores are combined by a deterministic verdict engine. The user can run one evaluation, retrieve a saved result, or submit a CSV batch. The dashboard and PDF report work from stored structured records.

## 3. Runtime and dependencies

Primary runtime: Python (3.11+ recommended). Dependency constraints are recorded in `requirements.txt`.

- FastAPI and Uvicorn: HTTP backend.
- Pydantic: request and judge-result validation.
- Streamlit: user interface, batch workflow, dashboard and exports.
- Requests: Gemini REST calls.
- python-dotenv: local environment loading.
- NumPy: vector operations and cosine similarity.
- SQLite: submissions, evaluations, batches and reference vectors.
- ReportLab: PDF report generation.
- pytest and HTTPX: automated testing.
- pypdf: PDF test inspection.

## 4. Repository implementation map

- `backend/app/main.py`: FastAPI application, lifespan DB initialization, health/submissions/knowledge-base routes and evaluation router registration.
- `backend/app/schemas.py`: `EvaluationSubmission` and `KnowledgeSearchRequest` Pydantic request contracts.
- `backend/app/evaluation_api.py`: evidence selection, `POST /evaluations`, result persistence and saved evaluation retrieval.
- `backend/app/orchestrator.py`: maps inputs to judge contracts, sequentially invokes judges, captures per-agent exceptions, and calls the verdict engine.
- `backend/app/storage.py`: SQLite schema and persistence/query helpers for individual results, batch runs and unified dashboard records.
- `backend/app/knowledge_base.py`: similarity-threshold configuration and filtering of retrieval results.
- `backend/app/pdf_reports.py`: structured ReportLab batch report, recommendations, claim-text lookup and de-duplication.
- `backend/agents/relevance_judge.py`: relevance score, category, strengths, issues and reasoning.
- `backend/agents/accuracy_judge.py`: evidence-based factual claims and accuracy score.
- `backend/agents/hallucination_judge.py`: supported/contradicted/insufficient-evidence claim status and finding flags.
- `backend/agents/completeness_judge.py`: requirement extraction and addressed/partially addressed/missing statuses.
- `backend/agents/verdict_agent.py`: weighted scoring, coverage, final category and critical issues.
- `backend/agents/gemini_http.py`: paced/retried Gemini HTTP helper for retryable status codes.
- `backend/retrieval/query_embedder.py`: Gemini Embedding 2 query vectors.
- `backend/retrieval/vector_search.py`: local SQLite vector loading, validation and NumPy similarity.
- `backend/retrieval/retriever.py`: query-embedding plus vector-search orchestration.
- `backend/retrieval/context_builder.py`: traceable evidence context construction.
- `frontend/batch_utils.py`: strict CSV parsing, aggregation, deduplicated claim counts, dashboard filters/summaries and CSV output.
- `frontend/status_utils.py`: clear completion/partial/error status messaging.
- `frontend/streamlit_app.py`: screens, API calls, batch persistence, dashboard and PDF download controls.

## 5. Data contracts

### 5.1 Submission input

`EvaluationSubmission` fields:

- `question`: required string, 3–5,000 characters, trimmed and non-blank.
- `ai_response`: required string, 1–20,000 characters, trimmed and non-blank.
- `reference_answer`: optional string, max 10,000 characters; blank normalizes to null.
- `source_document`: optional string, max 50,000 characters; blank normalizes to null.

The Evaluation API adds `supporting_evidence` and `retrieval` metadata to the evaluation payload after evidence preparation.

### 5.2 Judge output shape

Each judge returns a structured dictionary/Pydantic model. Common fields include a numeric score when assessable, reasoning, issues/claim assessments/requirement assessments, rubric version and model metadata where supplied. A judge may fail or return insufficient evidence. The orchestrator records exceptions by dimension and marks the evaluation `completed`, `partial`, or `failed` depending on how many required judge results were produced.

### 5.3 Evaluation result

A persisted evaluation contains:

- `evaluation_status`
- `results` keyed by `relevance`, `accuracy`, `hallucination`, `completeness`
- `agent_errors`
- `overall_score` (nullable)
- `final_verdict` (nullable)
- `verdict` with dimension scores, weights, contributions, score coverage, critical/major issues, reasoning summary and rubric version
- `supporting_evidence`
- `retrieval` status/match count/error metadata
- submission/evaluation IDs and timestamps in the API response/storage record

### 5.4 Evidence identifiers

A provided source document is represented as `SOURCE-DOC-001`. Retrieved references receive `KB-...` identifiers derived from chunk metadata. Each evidence object contains an ID and text; retrieved evidence may also preserve dataset, chunk, record and source metadata. An evidence ID indicates provenance, not proof that every claim in a response is supported by that passage.

## 6. Evaluation orchestration

`POST /evaluations` performs the following sequence:

1. Serialize/validate the submission.
2. If `source_document` is non-empty, package it as `SOURCE-DOC-001` with retrieval status `provided_source_document`.
3. Otherwise call `search_reference(question, 3)`. Retrieval failures are captured as `retrieval_failed`; no matches are represented as `no_matches`; successful passages as `retrieved`.
4. Save the original submission.
5. Call `run_evaluation()`.
6. Run Relevance, Accuracy, Hallucination Safety, and Completeness agents sequentially, each inside an exception boundary.
7. If the four-dimension workflow has results, call `evaluate_verdict()` (deterministic Python).
8. Persist the evaluation result, source evidence and retrieval status.
9. Return both IDs, timestamps and the structured result.

A judge failure does not automatically erase other judge results. Partial outputs are preserved and surfaced in the UI and PDF.

## 7. RAG implementation

### 7.1 Data preparation

- TruthfulQA: 817 processed source records, 892 chunks.
- SQuAD: 500-record pilot, 1,343 chunks.
- Combined: 1,317 source records, 2,235 chunks.
- Chunking: 500 characters, 100-character overlap.
- Embeddings: `gemini-embedding-2`, 3,072 dimensions; 2,235 embeddings verified in the included JSONL file.
- Index: `data/processed/reference_vectors.db`, built locally from the JSONL embeddings.

### 7.2 Query-time retrieval

When no source document is supplied, `retrieve_for_question()` calls Gemini Embedding 2 to embed the question. The vector search reads local SQLite vectors and uses NumPy cosine similarity to rank candidates. `KB_MIN_SIMILARITY_SCORE` defaults to 0.80 in the knowledge-base adapter. The evaluation API requests up to three passages. A query-embedding call consumes external Gemini API quota; the vector search itself is local.

### 7.3 Manual source versus RAG

A provided source document takes precedence and bypasses knowledge-base retrieval. The two provider comparison batches each had the same source document supplied in every CSV row; their evidence status was `provided_source_document`. The no-reference/no-source RAG branch was separately demonstrated using the watermelon-seed misconception test, which retrieved TruthfulQA evidence.

### 7.4 Reproduction of local vector index

From the project root with dependencies installed:

```cmd
python backend\scripts\build_vector_index.py
```

This command reads `data/processed/reference_embeddings.jsonl` and writes `data/processed/reference_vectors.db`. It does not make external API requests. Generating embeddings if the JSONL is absent does require external Gemini requests.

## 8. Scoring and verdict model

Rubric version in Verdict Agent: `m3.2-v1`.

| Dimension | Weight |
|---|---:|
| Accuracy | 30% |
| Relevance | 20% |
| Completeness | 25% |
| Hallucination Safety | 25% |

The available-score weighted average is normalized over the weights for dimensions with numeric scores. `score_coverage` is the sum of available dimension weights (0–1). Missing/insufficient judge scores are not converted to zero.

- Pass: at least 8.0/10 and full coverage.
- Needs Improvement: 5.0 to below 8.0, or incomplete score coverage (Pass withheld).
- Fail: below 5.0 or critical hallucination/contradiction override.
- Hallucination score 0–2 is considered critical risk.
- Explicit contradicted/fabricated findings from the Hallucination Judge can trigger a Fail override.

The weights and thresholds are project-defined. They are not presented as a universal evaluation standard.

## 9. Batch evaluation

CSV headers: required `question`, `ai_response`; optional `reference_answer`, `source_document`. File limit: 5 MB. Maximum: 100 non-empty data rows. Parser handles UTF-8 and UTF-8 BOM; header normalization is case-insensitive. It validates required and duplicate/empty headers, blank required fields, field lengths, extra values and malformed quoting.

Each valid row is posted sequentially to `/evaluations`. Invalid and failed rows remain in the result structure. The interface displays progress, completed/partial/failed/invalid counts, averages, verdicts, claim counts, records and expandable details. At completion, Streamlit stores the batch run and items in SQLite. A large batch can make many Gemini requests; the synthetic 1/25/50/100-row performance tests used mocked evaluators and are not live provider load tests.

## 10. SQLite schema

`data/submissions.db` is created by `initialize_database()`.

- `submissions(id, created_at, payload_json)`
- `evaluations(id, submission_id, created_at, status, result_json)`
- `batch_runs(id, created_at, source_name, summary_json)`
- `batch_run_items(batch_id, row_number, status, submission_id, evaluation_id, error, payload_json, evaluation_json)`

Batch rows reference successful individual submission/evaluation records where present. Fallback payload/evaluation JSON preserves invalid/unlinked rows. `get_dashboard_records()` deduplicates linked rows and combines single and batch records.

The submission database is intentionally not included in the source ZIP because it may contain personal evaluation inputs and run history. The demo CSV files and PDF reports are included separately as sanitized evidence.

## 11. Dashboard calculations

Dashboard functions are implemented in `frontend/batch_utils.py`:

- Average scores use numeric dimension values only; unavailable scores are excluded.
- Verdict counts are based on saved final verdicts; percentages should be interpreted over records with an available verdict.
- Dimension score distribution uses the 0–2, 2–4, 4–6, 6–8 and 8–10 bands; missing scores are excluded from all bands.
- Hallucination frequency is `unique flagged claims / unique assessable claims × 100`; duplicate claim IDs are not double-counted.
- Completeness summary counts missing and partially addressed aspects from structured assessment fields, deduplicating repeated wording within a response.
- Filters include source type, verdict, evaluation status, batch and weighted score range.
- Drill-down presents the selected record's original result and supporting evidence.

## 12. PDF report structure

`generate_batch_pdf()` in `backend/app/pdf_reports.py` receives saved batch data and returns PDF bytes. The report includes:

1. Batch metadata and source filename.
2. Executive summary and processing status.
3. Pass / Needs Improvement / Fail distribution.
4. Dimension averages and overall score.
5. Hallucination claim counts and frequency.
6. Deterministic advisory improvement recommendations.
7. Individual response details and IDs.
8. Per-dimension scores/status.
9. Accuracy claim assessments.
10. Completeness addressed/missing/partial requirements.
11. Flagged claims, classification, claim ID, reasoning and evidence IDs.
12. Supporting evidence passages, retrieval status, consolidated and individual judge reasoning, and agent errors where present.

The flagged-claim PDF helper resolves text by joining findings to Accuracy/Hallucination claim assessments using `claim_id`, then deduplicates repeated structures. This correction is covered by regression tests and was verified in both 22-page and 24-page final reports.

Recommendations are deterministic, advisory rules from stored batch metrics and findings. They are not agent assessments and do not change a verdict.

## 13. API reference

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health response |
| POST | `/submissions` | Validate and store submission only |
| POST | `/knowledge-base/search` | Search reference KB |
| POST | `/evaluations` | Run full evaluation and persist result |
| GET | `/evaluations/{evaluation_id}` | Retrieve stored evaluation |

FastAPI interactive docs: `http://127.0.0.1:8000/docs`. Batch run persistence, batch history and dashboard queries are performed by Streamlit through the shared Python storage module; they are not public batch HTTP routes in this code snapshot.

## 14. Environment variables and secrets

- `GEMINI_API_KEY` — required for judge and query embedding requests.
- `GEMINI_JUDGE_MODEL` — optional override; source default is `gemini-3.8-flash`.
- `API_BASE_URL` — optional Streamlit backend URL; default is local FastAPI `http://127.0.0.1:8000`.
- `KB_MIN_SIMILARITY_SCORE` — optional retrieval threshold; default 0.80.
- `GEMINI_API_BASE_URL` — optional base URL referenced by the Completeness Judge configuration; default is Google's Generative Language API base URL.

Use `.env.example` as a template. The actual `.env` is excluded. Never add keys, populated SQLite databases, or private run data to a public source archive.

## 15. Installation and operation

Follow `README.md`. Windows uses separate CMD windows for FastAPI and Streamlit. A local vector index should be built once from the included embeddings before relying on RAG. Single evaluations with a provided source can still use the given source evidence path without a vector index, but the no-source RAG path requires the local index and query embedding credentials.

## 16. Test evidence

Local Windows run evidence shared on 10 December 2026:

- Full suite: 221 passed, 1 warning, 4.15 seconds.
- Focused PDF suite after the claim-text fix V2: 18 passed, 0.89 seconds.
- Targeted end-to-end/storage/dashboard tests: 25 passed (reported during M4.3 verification).
- PDF claim-text regression: 4 newly added cases were included in the focused group.

The single warning was a non-fatal Starlette deprecation notice related to use of the HTTPX-based TestClient integration. No test failed. See `docs/TEST_AND_EVIDENCE_REGISTER.md`.

## 17. Security, accessibility and operational limitations

- This is a local development/research application; production deployment and authentication were not validated.
- Provider HTTP failures and quotas can make an individual judge unavailable. Successful dimension results are retained and the verdict records score coverage.
- One controlled GPT-6-labeled batch record produced a Hallucination Judge Pydantic validation error when the model returned a fabricated finding that did not meet the schema's evidence-backed contradicted rule. The Accuracy Judge still marked the numerical claim incorrect.
- A separate live judge request returned HTTP 503 during an earlier negative-response run.
- The source datasets are finite pilots; retrieval quality was not evaluated on a large labelled retrieval benchmark.
- The SQuAD pilot repeats context-derived chunks; retrieval-level duplicate suppression does not remove duplicates from the stored embedding corpus.
- Similarity scores are ranking values, not calibrated confidence probabilities.
- Performance tests at 1/25/50/100 rows used mocks, not the live Gemini service.
- The PDF is text-first and uses a linear content order; formal PDF/UA certification has not been performed. NVDA-assisted manual review was used during project operation, but no formal WCAG audit is claimed.
- The app's stored evaluation record does not include a first-class AI-response-provider field. For the demonstration, provider/source attribution is maintained through named CSV files and the run register.

## 18. Maintenance and next steps

- Add a dedicated provider/model/source field to the submission/batch schema and dashboard.
- Tighten Hallucination Judge output schema/prompt validation for fabricated/unsupported finding types and expand negative regression cases.
- Calibrate the overlap between Accuracy and Completeness scoring.
- Deduplicate SQuAD contexts before embedding generation, preserving all question/answer metadata.
- Add retrieval quality metrics on a labelled query set.
- Measure end-to-end live batch latency and error rates under realistic provider constraints.
- Perform a formal accessibility and PDF/UA review.
- Add authentication, authorization, deployment configuration, monitoring and retention controls before production use.
