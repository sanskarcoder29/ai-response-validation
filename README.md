# AI Response Validation System with Hallucination Detection Assistance

An evidence-aware platform for evaluating AI-generated answers across **relevance, factual accuracy, hallucination safety, and completeness**. It combines a Streamlit interface, FastAPI services, specialized LLM-as-a-Judge agents, retrieval-augmented evidence, deterministic verdict calculation, SQLite persistence, an evaluation dashboard, and PDF reporting.

> **Important:** This is a research and evaluation-assistance prototype. Model-generated scores and findings are advisory, can be affected by model/provider failures, and should be reviewed by a human. They are not a guarantee of factual correctness.

**Repository:** [sanskarcoder29/ai-response-validation](https://github.com/sanskarcoder29/ai-response-validation)

---

## Overview

The system accepts a question and an AI-generated response. A reference answer and source document can also be supplied. Evidence is prepared from the supplied source document or, when no source document is provided, from the local reference knowledge base. Four specialized judge agents produce structured assessments. A deterministic Python verdict engine combines the available scores and reports score coverage and critical findings.

Users can evaluate one response, retrieve a saved evaluation, or process a CSV batch. Structured results are stored in SQLite and used by the dashboard and PDF report generator.

## Key capabilities

- **Single-response evaluation** with a question, AI response, optional reference answer, and optional source document.
- **Four evaluation dimensions:** relevance, factual accuracy, hallucination safety, and completeness.
- **Evidence-grounded assessment** using a supplied source document or retrieved reference passages from the local knowledge base.
- **Claim-level findings** with supporting evidence identifiers and agent reasoning.
- **Deterministic weighted verdicts** with score coverage and critical-risk overrides.
- **Saved evaluation retrieval** using an evaluation ID.
- **CSV batch evaluation** with input validation, sequential processing, progress information, and row-level failure isolation.
- **Unified dashboard** combining single and batch records, with filters, score distributions, verdict summaries, hallucination statistics, completeness gaps, trends, issue summaries, and drill-down.
- **PDF batch reports** containing batch summaries, dimension scores, verdicts, recommendations, individual evaluation details, reasoning, evidence, and flagged claims.
- **SQLite persistence** for submissions, evaluations, batches, and the local reference-vector index.

## System architecture

```mermaid
flowchart TD
    U[User] --> UI[Streamlit interface]
    UI --> API[FastAPI backend]
    API --> EV[Evidence preparation]
    EV -->|Source document supplied| SD[Supplied source evidence]
    EV -->|No source document| RET[RAG retrieval]
    RET --> EMB[Gemini Embedding 2 query vector]
    EMB --> VDB[SQLite reference-vector index]
    VDB --> EVID[Ranked evidence passages]
    SD --> ORCH[Evaluation orchestrator]
    EVID --> ORCH
    ORCH --> R[Relevance judge]
    ORCH --> A[Accuracy judge]
    ORCH --> H[Hallucination safety judge]
    ORCH --> C[Completeness judge]
    R --> VER[Deterministic verdict engine]
    A --> VER
    H --> VER
    C --> VER
    VER --> DB[(SQLite evaluation storage)]
    DB --> DASH[Dashboard]
    DB --> PDF[PDF report export]
```

A supplied `source_document` takes precedence and is used directly as evidence; in that case, the knowledge-base retrieval branch is bypassed. When no source document is supplied, the system attempts retrieval from the local vector index. Query embedding uses the Gemini API; vector similarity search is performed locally with NumPy.

## Evaluation dimensions and verdict policy

Each judge uses a 0–10 score when the dimension is assessable. Missing or unavailable scores are not silently converted to zero.

| Dimension | Weight | Purpose |
|---|---:|---|
| Factual Accuracy | 30% | Assesses factual claims against the reference answer and evidence. |
| Relevance | 20% | Checks whether the response addresses the question and requested scope. |
| Completeness | 25% | Checks whether the requested aspects are addressed, partially addressed, or missing. |
| Hallucination Safety | 25% | Assesses whether claims are supported, contradicted, or insufficiently evidenced. |

The verdict engine normalizes the weighted score over dimensions with available numeric scores and reports score coverage separately.

- **Pass:** weighted score of at least 8.0/10 with full score coverage.
- **Needs Improvement:** weighted score from 5.0 to below 8.0, or incomplete score coverage where a Pass is withheld.
- **Fail:** weighted score below 5.0, or a qualifying critical hallucination/contradiction override.

These weights and thresholds are project-specific policy choices, not a universal evaluation standard. See the [scoring rubric](docs/m4_final/01_Documentation/SCORING_RUBRIC.md) for the detailed rules and rubric versions.

## Technology stack

- **Language:** Python 3.11 or later
- **Backend:** FastAPI, Pydantic, Uvicorn
- **Frontend:** Streamlit
- **Judge and query-embedding API:** Google Gemini REST API
- **Reference retrieval:** Gemini Embedding 2, SQLite vector storage, NumPy cosine similarity
- **Persistence:** SQLite
- **PDF generation:** ReportLab
- **Testing:** pytest, HTTPX, and pypdf

## Getting started (Windows)

### 1. Clone the repository

```cmd
git clone https://github.com/sanskarcoder29/ai-response-validation.git
cd ai-response-validation
```

### 2. Create and activate a virtual environment

```cmd
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

```cmd
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Configure the Gemini API key

```cmd
copy .env.example .env
```

Edit `.env` and set your API key:

```dotenv
GEMINI_API_KEY=your_gemini_api_key
```

Never commit or share the populated `.env` file, API keys, or screenshots containing secrets. The repository's `.env.example` is a template; it does not contain a working key.

### 5. Provision the reference knowledge base (RAG)

**The processed benchmark files, generated embedding JSONL, and SQLite vector database are not included in the Git repository.** They are local/generated data assets and are excluded from version control. The RAG path therefore requires the reference index to be provisioned separately.

The runtime retrieval module expects:

```text
data/processed/reference_vectors.db
```

To build this SQLite index from an existing embedding file, first place the prepared file at:

```text
data/processed/reference_embeddings.jsonl
```

Then run:

```cmd
python backend\scripts\build_vector_index.py
```

Building the SQLite index from an existing embedding JSONL file is a local operation and does not call the Gemini API. Obtaining and preprocessing the public benchmark data, or regenerating embeddings when the prepared JSONL file is unavailable, requires the dataset-preparation workflow described in [Dataset documentation](docs/DATASETS.md). Embedding generation and query-time embedding use the Gemini API and may consume quota.

The current local reference corpus was prepared from 817 TruthfulQA records and a 500-record SQuAD pilot, producing 2,235 chunks/embeddings with 3,072 dimensions. The SQuAD pilot contains repeated context-derived chunks; retrieval filters duplicate passages in returned results, but the stored collection itself has not been deduplicated.

The application can still evaluate a response against a user-supplied source document without using the local RAG index. The no-source retrieval path requires both a provisioned vector index and valid Gemini API configuration.

### 6. Start the application

Run the backend and frontend in **two separate Command Prompt windows**. Keep both windows open while using the application.

**CMD 1 — FastAPI backend:**

```cmd
cd /d "C:\path\to\ai-response-validation"
.venv\Scripts\activate
python -m uvicorn backend.app.main:app --reload
```

Backend: [http://127.0.0.1:8000](http://127.0.0.1:8000)
Interactive API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

**CMD 2 — Streamlit frontend:**

```cmd
cd /d "C:\path\to\ai-response-validation"
.venv\Scripts\activate
python -m streamlit run frontend\streamlit_app.py
```

Frontend: [http://localhost:8501](http://localhost:8501)

Replace `C:\path\to\ai-response-validation` with the directory where you cloned the repository. In the tested Windows setup, `python -m streamlit` is the recommended launch command.

## CSV batch format

The batch evaluator accepts a CSV file with these columns:

| Column | Required | Description |
|---|---|---|
| `question` | Yes | Original user question. |
| `ai_response` | Yes | AI-generated response to evaluate. |
| `reference_answer` | No | Optional trusted reference answer. |
| `source_document` | No | Optional supporting source text. |

- Maximum file size: **5 MB**.
- Maximum records: **100 non-empty data rows**.
- Rows are validated and processed sequentially.
- Invalid rows and individual evaluation failures are retained in the batch result rather than silently discarded.
- A live batch can make multiple Gemini API requests and may consume quota.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Backend health check. |
| `POST` | `/submissions` | Validate and store a submission without running the judge workflow. |
| `POST` | `/knowledge-base/search` | Retrieve candidate reference passages. |
| `POST` | `/evaluations` | Prepare evidence, run the four judges, calculate the verdict, and persist the result. |
| `GET` | `/evaluations/{evaluation_id}` | Retrieve a saved evaluation. |

Batch processing, batch history, and dashboard queries currently use the shared SQLite storage module from the Streamlit application; they are not separate public FastAPI batch endpoints.

## Run tests

From the project root with the virtual environment activated:

```cmd
python -m pytest --cache-clear -q
```

The recorded local Windows test run on 10 December 2026 completed with **221 passed and 1 non-fatal warning**. The warning concerned a deprecated Starlette/HTTPX test-client integration; no tests failed. Focused PDF regression tests completed with **18 passed**. See the [test and evidence register](docs/m4_final/01_Documentation/TEST_AND_EVIDENCE_REGISTER.md) for the recorded test scope and live evaluation evidence.

## Repository structure

```text
ai-response-validation/
├── backend/
│   ├── agents/          # Judge agents, verdict logic, Gemini HTTP helper
│   ├── app/             # FastAPI routes, orchestration, storage, PDF reports
│   ├── retrieval/       # Query embedding, vector search, evidence context
│   └── scripts/         # Dataset processing, chunking, embedding/index tools
├── benchmarks/          # Benchmark-generation and comparison utilities
├── data/                # Runtime data directory; generated/local assets excluded
├── docs/
│   ├── DATASETS.md
│   └── m4_final/
│       ├── 01_Documentation/
│       ├── 02_Demonstration/
│       ├── evidence/
│       └── README_FIRST.txt
├── frontend/             # Streamlit screens, batch utilities, dashboard
├── tests/                # Unit, integration, batch, dashboard, PDF, E2E tests
├── .env.example          # Environment-variable template
├── .gitignore
├── requirements.txt
└── README.md
```

## Project documentation

- [System architecture](docs/m4_final/01_Documentation/ARCHITECTURE.md)
- [Technical documentation](docs/m4_final/01_Documentation/TECHNICAL_DOCUMENTATION.md)
- [Scoring rubric and verdict policy](docs/m4_final/01_Documentation/SCORING_RUBRIC.md)
- [Dataset sources, attribution, and preparation](docs/DATASETS.md)
- [Requirement traceability](docs/m4_final/01_Documentation/REQUIREMENT_TRACEABILITY.md)
- [Test and evidence register](docs/m4_final/01_Documentation/TEST_AND_EVIDENCE_REGISTER.md)
- [Known limitations and follow-up work](docs/m4_final/01_Documentation/KNOWN_LIMITATIONS.md)
- [Final project report](docs/m4_final/01_Documentation/FINAL_PROJECT_REPORT.md)
- [Demonstration runbook](docs/m4_final/02_Demonstration/DEMONSTRATION_RUNBOOK.md)
- [First-read handover notes](docs/m4_final/README_FIRST.txt)

## Security, privacy, and current limitations

- Keep API keys in local environment variables or the hosting platform's secret manager. Do not commit `.env` files.
- Local SQLite submission/evaluation history may contain user-provided inputs and should not be published.
- The judge workflow depends on Gemini API availability, configured models, rate limits, and quota. A judge failure can produce a partial evaluation while other successful dimension results are retained.
- The benchmark corpus is a finite pilot, not a comprehensive reference knowledge base. SQuAD context duplication remains in the stored chunk/embedding corpus.
- The ChatGPT/GPT-6-labelled and Gemini challenge sets are small controlled four-case datasets. Their results are descriptive demonstrations, not statistically representative model rankings.
- Synthetic batch-size tests used mocked evaluators; live Gemini throughput at those batch sizes has not been established.
- The application was validated as a local research prototype. Production authentication, authorization, concurrent multi-user workloads, monitoring, backup/retention policies, and deployment hardening have not been verified.
- PDF output uses a linear, text-first reading order. Formal PDF/UA certification and a formal WCAG audit have not been performed.

For the full list of known limitations and recommended improvements, see [Known limitations](docs/m4_final/01_Documentation/KNOWN_LIMITATIONS.md).

## Dataset attribution

The reference-data workflow uses public benchmark datasets:

- [TruthfulQA on Hugging Face](https://huggingface.co/datasets/domenicrosati/TruthfulQA) — consult the dataset card for its licence and attribution requirements.
- [SQuAD on Hugging Face](https://huggingface.co/datasets/rajpurkar/squad) — consult the dataset card for its licence and attribution requirements.

Dataset licences are separate from the source-code licence. Preserve the original dataset attribution and comply with each dataset's terms when obtaining or redistributing benchmark data.

## License

The repository includes a `LICENSE` file. See that file for the terms applicable to this project's source code. Third-party benchmark datasets retain their own licences and attribution requirements.
