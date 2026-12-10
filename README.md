# AI Response Validation System with Hallucination Detection Assistance

**Project status:** Milestones 1–4 implementation and local validation completed within the documented scope. The final mentor-facing demonstration recording remains an operator activity.

## Project summary

This Python application evaluates AI-generated responses across four dimensions: Relevance, Factual Accuracy, Hallucination Safety, and Completeness. It combines a Streamlit interface, FastAPI evaluation API, Gemini-based judge agents, a local evidence-retrieval pipeline, a deterministic weighted verdict engine, SQLite persistence, a unified dashboard, and batch PDF exports.

The project is an evaluation-assistance tool. Its scores and labels are model-generated assessments grounded in supplied or retrieved evidence; they are not a guarantee of correctness and should be reviewed by a human.

## Implemented capabilities

- Single-response submission, evaluation, result display, and saved-result retrieval.
- Evidence preparation: a supplied source document is used directly; otherwise, the application attempts reference retrieval from the local knowledge base.
- Four independent judge dimensions: relevance, factual accuracy, hallucination safety, and completeness.
- Deterministic weighted verdicts with score coverage and critical-risk overrides.
- CSV batch evaluation with row validation, sequential processing, row-level failure isolation, and SQLite batch history.
- Unified dashboard for single and batch records, filters, score distributions, verdict counts, hallucination summaries, completeness gaps, issue summaries, trends, and drill-down.
- PDF batch reports with metadata, aggregate results, recommendations, individual judge reasoning, claim assessments, completeness findings, evidence, and flagged claims.

## Technology stack

- Python 3.11 or later (the project has been run in the user's Windows environment).
- FastAPI, Pydantic, Uvicorn.
- Streamlit.
- Google Gemini REST API for the four judge agents and Gemini Embedding 2 query embeddings.
- SQLite for submissions, evaluations, batch history, and the reference vector index.
- NumPy for cosine similarity.
- ReportLab for PDF report generation.
- pytest for automated tests.

See [`docs/TECHNICAL_DOCUMENTATION.md`](docs/TECHNICAL_DOCUMENTATION.md) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Setup (Windows Command Prompt)

1. Create and activate a virtual environment:

```cmd
python -m venv .venv
.venv\Scripts\activate
```

2. Install dependencies:

```cmd
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

3. Create local configuration:

```cmd
copy .env.example .env
```

Edit `.env` locally and set `GEMINI_API_KEY`. Do not share `.env`, screenshots containing the key, or a populated `data/submissions.db`.

4. Build the local reference-vector SQLite index from the included embedding JSONL file:

```cmd
python backend\scripts\build_vector_index.py
```

This index-build command is local and does not call the Gemini API. The checked-in source archive includes 2,235 reference embeddings (3,072 dimensions each) in `data/processed/reference_embeddings.jsonl`. The generated `data/processed/reference_vectors.db` is intentionally excluded from the submission archive and can be rebuilt with the command above.

If the embedding JSONL is absent in another copy, follow the dataset/embedding preparation instructions in [`docs/DATASETS.md`](docs/DATASETS.md); embedding generation and query embedding require external Gemini API requests and may consume quota.

## Run the application (two terminals)

**CMD 1 — FastAPI backend:**

Replace the example folder path below with the directory where you extracted the project.

```cmd
cd /d "C:\path\to\ai-response-validation"
.venv\Scripts\activate
python -m uvicorn backend.app.main:app --reload
```

Backend: `http://127.0.0.1:8000`
Interactive API documentation: `http://127.0.0.1:8000/docs`

**CMD 2 — Streamlit frontend:**

Use the same project-folder path in the second terminal.

```cmd
cd /d "C:\path\to\ai-response-validation"
.venv\Scripts\activate
python -m streamlit run frontend\streamlit_app.py
```

Frontend: `http://localhost:8501`

`python -m streamlit` is the recommended Windows command in the tested setup. Keep CMD 1 and CMD 2 running while using the application.

## CSV batch format

Required headers: `question`, `ai_response`
Optional headers: `reference_answer`, `source_document`
Limits: 5 MB and 100 non-empty data rows.

Valid records are submitted sequentially through `POST /evaluations`; each uses the same four-judge orchestration and persistence path. A live batch can make multiple Gemini API requests and may consume quota.

## Test suite

From the project root with the virtual environment active:

```cmd
python -m pytest --cache-clear -q
```

Recorded Windows test evidence on 10 December 2026: **221 passed, 1 non-fatal warning**. The warning concerns Starlette's deprecated HTTPX test-client integration. Focused PDF regression tests reported **18 passed**. See [`docs/TEST_AND_EVIDENCE_REGISTER.md`](docs/TEST_AND_EVIDENCE_REGISTER.md).

## API endpoints

- `GET /health` — backend health.
- `POST /submissions` — validate and store a submission without running the judge workflow.
- `POST /knowledge-base/search` — retrieve candidate reference passages.
- `POST /evaluations` — execute evidence preparation, four judges, verdict calculation, and persistence.
- `GET /evaluations/{evaluation_id}` — retrieve a saved evaluation.

Batch persistence and dashboard/history queries currently call the local SQLite storage module from the Streamlit application; they are not separate public FastAPI batch endpoints.

## Repository map

- `backend/agents/` — four judge agents, Gemini HTTP helper, verdict agent.
- `backend/app/` — FastAPI entry point, evaluation API, orchestrator, storage, knowledge base, PDF reports, schemas.
- `backend/retrieval/` — Gemini query embeddings, vector search, retrieval orchestration, evidence context.
- `backend/scripts/` — dataset, chunk, embedding, and vector-index preparation utilities.
- `frontend/` — Streamlit interface and batch/dashboard helpers.
- `tests/` — unit, integration, CSV, dashboard, PDF, and end-to-end tests.
- `data/` — public dataset snapshots, chunks, and reference embeddings; local databases are generated locally and excluded.
- `docs/` — milestone reports, technical documents, final report, demonstration runbook, test evidence, and limitations.

## Important limitations

- Judge calls and query embedding depend on Gemini API availability, quotas, and the locally configured model.
- The ChatGPT/GPT-6 and Gemini batch results are controlled challenge-set results, not a statistically representative model leaderboard.
- One ChatGPT batch record had a Hallucination Judge Pydantic validation error and was correctly recorded as partial; its Accuracy Judge still identified the unsupported numerical claim.
- A live judge HTTP 503 was observed in a separate test. The system preserves other successful judge results and surfaces the failure.
- Performance tests at 1/25/50/100 rows used mocked evaluators; live Gemini throughput at those batch sizes was not measured.
- PDF reports use a linear, text-first reading order; formal PDF/UA certification has not been performed.
- The SQuAD pilot contains repeated context chunks. Retrieval suppresses duplicate passages in returned results, but the stored chunk/embedding collection remains duplicated.

See [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md) for the complete list and recommended follow-up work.
