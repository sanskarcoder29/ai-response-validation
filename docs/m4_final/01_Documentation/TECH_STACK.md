# Technology Stack — Current M4 Implementation

**Updated:** 10 December 2026

## Runtime and application

- Python 3.11+ recommended; Python is used for API, UI, agents, retrieval and testing.
- FastAPI + Uvicorn: backend application and HTTP API.
- Pydantic v2: input and agent-result schemas.
- Streamlit: single evaluation, saved retrieval, CSV batch, dashboard and PDF download UI.
- SQLite: submission/evaluation history, batch runs/items and reference vectors.
- NumPy: cosine similarity over stored vectors.
- ReportLab: text-first batch PDF reports.

## Model/API integrations

- Google Gemini REST API: all four judge agents, using `GEMINI_JUDGE_MODEL` with source default `gemini-3.8-flash`.
- Google Gemini Embedding 2 (`gemini-embedding-2`): reference and query embeddings, 3,072 dimensions.
- Requests: HTTP transport and Gemini REST calls.
- python-dotenv: local `.env` configuration.

## Data and testing

- TruthfulQA and a 500-record SQuAD pilot: local reference sources.
- JSON/JSONL: raw/processed data, chunks and reference embeddings.
- SQLite vector index: reference passage text, metadata, vectors and norms.
- pytest and HTTPX: unit/integration tests and API testing.
- pypdf: PDF content assertions in tests.

## Key operational configuration

- `GEMINI_API_KEY` — live judge and query-embedding credentials.
- `GEMINI_JUDGE_MODEL` — optional judge-model override.
- `API_BASE_URL` — optional Streamlit-to-FastAPI base URL.
- `KB_MIN_SIMILARITY_SCORE` — reference retrieval threshold (default 0.80).

API keys must be stored in `.env`, which is ignored by Git and excluded from the submission pack. `RAGAS`, `TruLens`, and ChromaDB are not part of the current runtime path; they appear only in earlier research/implementation history.
