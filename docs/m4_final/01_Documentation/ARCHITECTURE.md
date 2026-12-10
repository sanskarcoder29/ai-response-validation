# Current System Architecture

**Project:** Development of AI Response Validation System with Hallucination Detection Assistance
**Current snapshot:** 10 December 2026

## 1. Overview

The application is a local Streamlit + FastAPI system. It accepts a question and AI response, prepares source evidence, invokes four specialized judge agents, calculates a deterministic weighted verdict, and saves structured results in SQLite. Streamlit also processes CSV batches, persists batch history, builds unified dashboard views, and generates PDF reports from saved batch records.

## 2. Component architecture

```text
User
  |
  v
Streamlit UI (frontend/streamlit_app.py)
  |-- Single evaluation form
  |-- Saved evaluation retrieval
  |-- Batch CSV validation and sequential execution
  |-- Unified dashboard and saved-batch report export
  |
  +---- HTTP ----> FastAPI (backend/app/main.py)
                       |-- /health
                       |-- /submissions
                       |-- /knowledge-base/search
                       |-- /evaluations
                       |-- /evaluations/{evaluation_id}
                       |
                       v
                Evaluation API + evidence preparation
                       |
          +------------+-------------+
          |                          |
          v                          v
  Supplied source document     Reference KB retrieval
  (direct evidence)            if no source document
                                  |
                                  v
                         Gemini Embedding 2 query vector
                                  |
                                  v
                         SQLite vector index + NumPy
                                  |
                                  v
                         Ranked candidate evidence
          |                          |
          +------------+-------------+
                       |
                       v
              Evaluation Orchestrator
                       |
        +--------------+--------------+--------------+
        |              |              |              |
        v              v              v              v
    Relevance       Accuracy     Hallucination   Completeness
      Judge           Judge          Judge          Judge
        |              |              |              |
        +--------------+--------------+--------------+
                       |
                       v
                Deterministic Verdict Agent
                       |
                       v
              Structured result + evidence
                       |
                       v
             SQLite submissions/evaluations
                       |
          +------------+-------------+
          |                          |
          v                          v
   Unified Dashboard           Batch PDF exporter
   (Streamlit + storage)        (ReportLab)
```

The four judge agents call the configured Gemini judge model through REST. The Verdict Agent is deterministic Python code and does not make an LLM/API call. Batch CSV rows are processed sequentially through the same `POST /evaluations` endpoint used by single evaluation. Streamlit then saves a batch summary and row links to SQLite using the storage module.

## 3. Single-evaluation data flow

1. The user supplies a question and AI response; reference answer and source document are optional.
2. Pydantic validates the request (`question`: 3–5,000 characters; `ai_response`: 1–20,000; `reference_answer`: up to 10,000; `source_document`: up to 50,000).
3. Evidence is prepared. If a non-empty `source_document` is provided, it is packaged as `SOURCE-DOC-001` and knowledge-base retrieval is bypassed. Otherwise, `search_reference(question, 3)` is attempted.
4. When knowledge-base retrieval is required, the query is embedded using Gemini Embedding 2, then the query vector is searched locally against the SQLite reference vector database using NumPy cosine similarity. The default minimum similarity threshold is `KB_MIN_SIMILARITY_SCORE=0.80`.
5. The orchestrator maps inputs to the four judge contracts and invokes the judges sequentially. Individual exceptions are captured by dimension so completed results can be retained.
6. The Verdict Agent normalizes the available dimension scores, calculates weighted score and coverage, applies thresholds and critical overrides, and creates a consolidated reasoning summary.
7. The API stores both the submission and evaluation in SQLite and returns IDs, structured results, evidence and retrieval status.
8. The saved result can be retrieved by evaluation ID and displayed by Streamlit.

## 4. Judge responsibilities

- **Relevance Judge** (`backend/agents/relevance_judge.py`): determines whether the response answers the question and meets requested scope; returns a 0–10 score, category, reasoning, strengths and issues.
- **Accuracy Judge** (`backend/agents/accuracy_judge.py`): checks factual claims against an optional reference answer and supporting evidence; returns score, claim assessments, classifications, reasoning and evidence IDs.
- **Hallucination Safety Judge** (`backend/agents/hallucination_judge.py`): evaluates whether claims are supported, contradicted or insufficiently evidenced; emits claim assessments and finding/flag types such as unsupported, fabricated or contradicted when schema constraints are satisfied.
- **Completeness Judge** (`backend/agents/completeness_judge.py`): derives requirements from the question/reference context and classifies each as addressed, partially addressed or missing; focuses on coverage, not factual correctness.
- **Verdict Agent** (`backend/agents/verdict_agent.py`): combines structured judge outputs deterministically; no model call.

The agents use rubric versions identified in code (Relevance/Accuracy/Hallucination `m2.1-v1`, Completeness `m3.1-v1`, Verdict `m3.2-v1`). The default judge model in the source code is `gemini-3.8-flash`; the environment variable `GEMINI_JUDGE_MODEL` can override it. A live-run model label should be confirmed from its actual configuration/output, not inferred from the code default.

## 5. RAG and reference data

Reference sources: TruthfulQA (`domenicrosati/TruthfulQA`, 817 records) and a 500-record SQuAD pilot (`rajpurkar/squad`). The local pipeline produces 2,235 chunks and 2,235 embeddings. Chunk size is 500 characters with 100-character overlap. The embedding model is `gemini-embedding-2`, with 3,072 dimensions. Reference embeddings are stored in JSONL and converted to a local SQLite vector database by `backend/scripts/build_vector_index.py`.

The submitted source package includes the embedding JSONL but excludes the generated SQLite vector database. Rebuild the local index with `python backend/scripts/build_vector_index.py`; that operation is local and uses no external API. Query-time embedding still requires a Gemini API request.

**Evidence-path distinction:** A user-supplied source document is used directly and bypasses RAG. RAG status is `retrieved` only when the source document is absent and knowledge-base passages are found. The two four-row provider benchmark CSVs included a source document, so those batch evaluations used `provided_source_document`, not the RAG retrieval branch. A separate live watermelon-seed evaluation, with no manually supplied reference or source document, demonstrated retrieval from TruthfulQA.

## 6. Verdict calculation

Weights (`m3.2-v1`): Accuracy 30%; Relevance 20%; Completeness 25%; Hallucination Safety 25%.

For scored dimensions only:

`overall = sum(score × configured_weight) / sum(weights for available scores)`

`score_coverage = sum(configured weights for dimensions with a numeric score)`

- Pass: overall score at least 8.0 and full dimension coverage.
- Needs Improvement: 5.0 to below 8.0; also used when a numeric score exists but dimension coverage is incomplete (Pass withheld).
- Fail: below 5.0, or a critical hallucination/contradiction override.
- Hallucination Safety score 0–2 is critical-risk. Evidence-backed contradicted/fabricated findings can also trigger Fail.
- Missing/unavailable judge scores are not silently converted to zero.

These thresholds are the project's implemented rubric, not an external standard or a claim of mentor approval.

## 7. Persistence model

SQLite application database: `data/submissions.db`.

- `submissions`: `id`, `created_at`, `payload_json`.
- `evaluations`: `id`, `submission_id`, `created_at`, `status`, `result_json`.
- `batch_runs`: `id`, `created_at`, `source_name`, `summary_json`.
- `batch_run_items`: `batch_id`, `row_number`, `status`, optional submission/evaluation IDs, error, fallback payload/evaluation JSON. A foreign key links items to the batch run.

The dashboard obtains a unified view from `storage.get_dashboard_records()`. It links batch items to canonical evaluation rows and avoids double-counting successful batch-linked evaluations; unlinked invalid/failed batch rows remain visible.

## 8. Dashboard and PDF modules

Dashboard helpers in `frontend/batch_utils.py` calculate score averages, verdict counts, dimension distributions, unique assessable/flagged claim counts, completeness omissions, recurring issues and CSV exports. Streamlit filters by source, batch, verdict, status and overall score range and supports drill-down.

PDF generation is implemented in `backend/app/pdf_reports.py` using ReportLab. Reports are created from saved batch records and include batch metadata, executive summary, verdict distribution, dimension averages, hallucination analysis, deterministic improvement recommendations, individual response details, judge reasoning, Accuracy claims, Completeness findings, flagged claims and source evidence. The flagged-claim helper joins finding objects to claim assessments by `claim_id` and de-duplicates entries.

Recommendations are deterministic advisory rules based on batch metrics/findings; they are not another judge score and do not alter verdicts. Reports use a text-first linear flow. PDF/UA tagging and formal assistive-technology certification have not been established.

## 9. API surface

- `GET /health`
- `POST /submissions` — stores an input only; does not invoke judges.
- `POST /knowledge-base/search` — query the reference knowledge base.
- `POST /evaluations` — run evidence preparation, judges, verdict, and persistence.
- `GET /evaluations/{evaluation_id}` — retrieve a saved evaluation.

Batch persistence/history and dashboard retrieval are currently direct local-storage calls from Streamlit, not public FastAPI batch endpoints.

## 10. Batch CSV workflow

Required: `question`, `ai_response`. Optional: `reference_answer`, `source_document`. Maximum 5 MB and 100 non-empty data rows. Parser supports UTF-8/UTF-8 BOM and checks missing/empty/duplicate headers, blank required values, text-length limits, malformed CSV quoting and extra values. Each valid row is submitted sequentially via `/evaluations`. Invalid/error rows are retained in the batch result; one row's failure does not automatically terminate later rows. Live evaluation may consume Gemini quota.

## 11. Operational and security notes

- Keep `GEMINI_API_KEY` in a local `.env` file; never commit it or paste it into reports/screenshots.
- The source archive includes `.env.example` only; it excludes `.env`, local submission DB, generated vector DB, backups and caches.
- The app has been validated in local development. Production deployment, authentication/authorization, multi-user concurrency, and service-level monitoring are outside the verified scope.
- Preserve a copy of the current `data/submissions.db` before doing local database maintenance.
