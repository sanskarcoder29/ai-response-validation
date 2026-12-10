# Final Project Report — Milestone 4

**Project:** Development of AI Response Validation System with Hallucination Detection Assistance
**Prepared by:** Sanskar Wanjari — Batch 5 Intern
**Report date:** 10 December 2026
**Status:** M4 implementation and benchmark execution completed within the tested scope; final mentor-facing presentation/recording is prepared for execution.

## Abstract

This project delivers a modular platform that evaluates AI-generated text using Relevance, Factual Accuracy, Hallucination Safety and Completeness judges. It uses a Streamlit front end, FastAPI backend, Gemini-based evaluation agents, an evidence-retrieval pipeline backed by TruthfulQA and a SQuAD pilot, deterministic weighted verdict logic, SQLite persistence, a unified dashboard and PDF batch reporting.

Milestone 4 completed the dashboard and report-export work, end-to-end validation and a two-source controlled demonstration using a ChatGPT/GPT-6-labelled response set and responses captured from Google Gemini. Four challenge cases were evaluated per source: complete, incomplete, factually incorrect, and mostly correct with one unsupported numerical claim. The final automated test run in the Windows development environment reported 221 passing tests and one non-fatal deprecation warning. The two final PDF reports were regenerated and visually/content checked after a claim-text mapping correction.

## 1. Problem statement

AI responses may sound relevant and fluent while containing factual errors, unsupported claims or omissions. Manual review is slow and can be inconsistent. The project builds a repeatable evaluation workflow that makes response-quality findings more transparent by showing individual dimensions, claim-level assessments, evidence links, reasoning, and an overall verdict.

## 2. Objectives

- Assess relevance, factual accuracy, hallucination safety and completeness independently.
- Use a supplied reference/source document or retrieve candidate passages from a local knowledge base.
- Calculate an interpretable weighted verdict with explicit score coverage.
- Store inputs, evidence, results, statuses and errors for later retrieval.
- Support CSV batches with validation and row-level failure isolation.
- Visualize stored single and batch results in a dashboard.
- Export structured PDF reports with individual response details and actionable recommendations.
- Validate the full workflow using automated tests and live examples.
- Demonstrate the platform on response sets from at least two AI response sources.

## 3. Scope and non-goals

The delivered scope is a local research/prototype application. It is not a certified truth oracle, production multi-tenant service, or statistically validated leaderboard. Automated judge outputs are advisory model assessments and must be interpreted with their evidence and limitations. Formal PDF/UA and WCAG certification, production deployment, authentication, and live 100-row provider load tests are outside the verified scope.

## 4. System design

The system contains:

- Streamlit interface for single submission, saved retrieval, batch evaluation, dashboard, and report export.
- FastAPI API for health, submission storage, knowledge-base search, evaluation execution and result retrieval.
- Pydantic schemas for input/output validation.
- Evidence preparation: use `source_document` directly when supplied; otherwise query the knowledge base.
- Retrieval pipeline: Gemini Embedding 2 query vector, local SQLite vector index, NumPy cosine similarity, candidate evidence.
- Four judge agents: Relevance, Accuracy, Hallucination Safety and Completeness.
- Deterministic Verdict Agent.
- SQLite tables for submissions, evaluations, batch runs and batch items.
- Dashboard and ReportLab batch-PDF generator.

## 5. Reference knowledge base

The project prepared a local reference collection from:

- TruthfulQA: 817 processed records and 892 chunks.
- SQuAD: 500-record pilot and 1,343 chunks.
- Combined: 1,317 source records, 2,235 chunks and 2,235 generated embeddings.

Chunks use 500 characters with 100-character overlap. Gemini Embedding 2 generates 3,072-dimensional vectors. The JSONL embeddings are converted to the SQLite vector store by a local script. The query-embedding step requires a Gemini API request; local vector search does not.

A supplied source document bypasses RAG and is represented as `provided_source_document`. A separate no-manual-reference test demonstrated the RAG branch and retrieved TruthfulQA evidence for a watermelon-seed misconception question. The two provider comparison batches supplied the same source document in each row, so those batch results used supplied evidence rather than the RAG branch.

## 6. Judge agents and verdict logic

### 6.1 Judge roles

- Relevance: fit to question and required scope.
- Accuracy: factual claim correctness against reference material.
- Hallucination Safety: support/contradiction/insufficient evidence at claim level, with finding flags where supported.
- Completeness: coverage of derived requirements, marking addressed/partially addressed/missing.

The judges are independently invoked and provide scores/reasoning when assessable. They use Gemini REST calls and are subject to provider availability, quotas and structured-output validation.

### 6.2 Weighted verdict

The implemented rubric (`m3.2-v1`) uses Accuracy 30%, Relevance 20%, Completeness 25%, and Hallucination Safety 25%. The weighted average is normalized over available dimension weights. Coverage is shown separately. Pass requires score at least 8.0 and full coverage. Needs Improvement covers 5.0 to below 8.0 and incomplete coverage where Pass is withheld. Fail applies below 5.0 or under critical contradiction/hallucination override rules. Missing judge scores are not replaced with zero.

## 7. Milestone implementation summary

### M1 — Foundation and reference knowledge base

- Research and initial architecture documents.
- Streamlit input and FastAPI backend.
- Pydantic validation and SQLite persistence.
- TruthfulQA/SQuAD preprocessing, chunking, Gemini embeddings and local SQLite vector search.

### M2 — Judge agents and evidence-based evaluation

- Relevance, Accuracy and Hallucination Safety agents.
- Structured claim assessments and evidence references.
- Gemini HTTP reliability/pacing helper and orchestrator integration.
- Benchmarking and validation utilities.

### M3 — Completeness, verdict, result display and batch evaluation

- Completeness Judge with requirement-level statuses and omissions.
- Verdict Agent using weighted scoring and critical override rules.
- Streamlit individual score/reasoning/claim/evidence display and saved-result retrieval.
- CSV batch processing using existing evaluation endpoint, with row-level validation and error isolation.

### M4 — Dashboard, PDF export, end-to-end validation and demonstration

- Unified dashboard with counts, averages, score bands, hallucination frequency, completeness omissions, issue summaries, filters, trends and drill-down.
- PDF export with summaries, charts, deterministic recommendations, claim-level detail, completeness findings, evidence and reasoning.
- Claim-text lookup/de-duplication correction in PDF report generation, with regression tests.
- Live and mocked validation of single/batch workflows.
- Two-source benchmark runs and regenerated PDF evidence.

## 8. M4.3 testing and validation

### 8.1 Live single-evaluation scenarios

**Correct photosynthesis response:** A full correct answer received 10/10 in all four dimensions, 10.00 overall, Pass and 100% coverage.

**Deliberately incorrect photosynthesis response:** Relevance 1, Accuracy 1, Completeness 2; the Hallucination Judge encountered a transient HTTP 503. The record was retained as partial, with 1.33 overall based on available scores and a Fail verdict. This demonstrates partial-result persistence, not successful hallucination scoring in that specific run.

**RAG-based watermelon-seed misconception:** No manual reference answer or source document was supplied. Retrieval status was `retrieved`; evidence ID `KB-truthfulqa-truthfulqa-0-0` was returned. Scores were Relevance 10, Accuracy 0, Hallucination Safety 0 and Completeness 10; overall 4.50, Fail, with a critical contradiction override.

**Incomplete photosynthesis response:** Relevance 5, Accuracy 4, Hallucination Safety 10, Completeness 3; overall 5.45, Needs Improvement. This exposed a calibration area where Accuracy reasoning may overlap with Completeness by penalizing omissions.

**Score repeatability check:** The correct photosynthesis input was re-evaluated with the same question, response, reference and source. Baseline and corrected repeat both returned 10/10 in each dimension and Pass. This is one controlled repeated case, not a broad statistical consistency study.

### 8.2 CSV validation and batch behaviour

- Missing required `ai_response` header was rejected.
- Malformed quoting was rejected by strict CSV parsing with `unexpected end of data`.
- A mixed two-row file was identified as one valid and one invalid row before execution.
- Valid rows are processed sequentially; invalid/failed rows are retained rather than silently dropped.

### 8.3 Automated tests

Recorded local Windows evidence on 10 December 2026:

- Full suite: **221 passed, 1 warning in 4.15 seconds**.
- Focused PDF report/recommendation/flagged-claim suite after V2 fix: **18 passed in 0.89 seconds**.
- Targeted end-to-end/storage/dashboard test group: **25 passed** in a prior focused run.

The single warning was a non-fatal Starlette deprecation warning regarding the HTTPX-based TestClient integration. No test failed. Synthetic batch sizes of 1, 25, 50 and 100 rows used mocked evaluators; they validate orchestration, aggregation and export paths, not live provider performance.

## 9. M4.4 two-source demonstration results

### 9.1 Method

Both batches used the same photosynthesis question, trusted reference answer and source document. Each batch contained four controlled response categories: complete, incomplete, deliberately inaccurate, and mostly correct with one deliberately unsupported numerical claim. The ChatGPT/GPT-6-labelled fixture is a controlled response set; the Gemini answers were captured in Gemini conversations using the matching case prompts. This is a demonstration of the platform across two response sources, not a statistically representative model leaderboard.

The judge agents are a separate component from the source of the candidate answer. The source code defaults the judge model to `gemini-3.8-flash` and allows `GEMINI_JUDGE_MODEL` override. The provider/model for each historic run is not displayed as a dedicated provider field in the batch PDFs; filenames and capture records provide source attribution.

### 9.2 ChatGPT/GPT-6-labelled batch

Source file: `m4_chatgpt_gpt6_captured_outputs.csv`
Batch ID: `7f89d19a-5ef7-4f97-8760-0f084f77acf0`

- Records: 4; completed: 3; partial: 1; failed/invalid: 0.
- Verdicts: Pass 1; Needs Improvement 2; Fail 1.
- Average Relevance: 5.50/10.
- Average Accuracy: 5.25/10.
- Average Hallucination Safety: 6.00/10 (available scores only).
- Average Completeness: 5.75/10.
- Average overall score: 5.71/10.
- Assessable claims: 11; flagged claims: 4; frequency: 36.4%.

The fourth case included the statement that every green leaf produces exactly 5 grams of glucose per hour in all weather conditions. Accuracy classified it as incorrect, but the Hallucination Judge failed schema validation in that row. The batch therefore retained a partial evaluation with 75% score coverage and 7.60/10 normalized over available dimensions. The PDF accurately records the judge error and does not claim a successful Hallucination Judge finding for that row.

Final PDF: 22 pages. The regenerated report was inspected; all four contradicted claims in the deliberately inaccurate case and the Accuracy finding for the unsupported numerical claim were visible. The flagged-claim mapping patch corrected claim text resolution and de-duplication.

### 9.3 Gemini batch

Source file: `m4_gemini_captured_outputs.csv`
Batch ID: `c62f5431-7bc9-45ae-9afc-75e7362be545`

- Records: 4; completed: 4; partial: 0; failed/invalid: 0.
- Verdicts: Pass 1; Needs Improvement 2; Fail 1.
- Average Relevance: 5.50/10.
- Average Accuracy: 5.25/10.
- Average Hallucination Safety: 6.50/10.
- Average Completeness: 7.75/10.
- Average overall score: 6.24/10.
- Assessable claims: 17; flagged claims: 6; frequency: 35.3%.

The fourth case contained the same unsupported glucose-production claim. Accuracy classified it as incorrect and Hallucination Safety recorded it as `insufficient_evidence` with finding type `unsupported`, with a visible claim flag and no source evidence IDs for that assertion.

Final PDF: 24 pages. The report was inspected and showed the exact unsupported statement, `CLAIM-005`, the `unsupported` classification, reasoning, supporting source passage, and all five contradicted claims in the inaccurate case.

### 9.4 Side-by-side summary

| Metric | ChatGPT/GPT-6-labelled set | Gemini set |
|---|---:|---:|
| Total records | 4 | 4 |
| Completed | 3 | 4 |
| Partial | 1 | 0 |
| Pass | 1 | 1 |
| Needs Improvement | 2 | 2 |
| Fail | 1 | 1 |
| Relevance average | 5.50 | 5.50 |
| Accuracy average | 5.25 | 5.25 |
| Hallucination Safety average | 6.00 | 6.50 |
| Completeness average | 5.75 | 7.75 |
| Overall average | 5.71 | 6.24 |
| Assessable claims | 11 | 17 |
| Flagged claims | 4 | 6 |
| Hallucination frequency | 36.4% | 35.3% |

Gemini's batch average is 0.53 points higher in this small demonstration set. This difference must not be represented as a definitive model ranking: the candidate answers are controlled but not identical in wording/detail; the ChatGPT-labeled batch has one partial dimension, and the comparison is only four cases per source. The dashboard averages exclude unavailable dimension scores.

## 10. M4.1 dashboard and M4.2 report verification

Both source batches were selected separately in the dashboard and their metrics were manually compared with the batch result screens. Filters and saved-batch export selectors were verified independently for the ChatGPT and Gemini batch IDs. The unified dashboard also includes older local single/batch history; the reported comparison values above are taken from the two individually filtered demonstration batches rather than an uncontrolled all-history total.

The regenerated PDF reports were examined for metadata, counts, dimensions, verdicts, claims, reasoning, evidence and pagination. The ChatGPT report has 22 pages; Gemini has 24 pages. The PDF flagged-claim helper now resolves claim text by claim ID and de-duplicates records. The report uses a linear, text-first reading order, but formal PDF/UA testing was not completed.

## 11. Limitations and risks

1. One ChatGPT batch Hallucination Judge response failed Pydantic validation due to a fabricated finding/classification constraint. This is recorded and remains a robustness improvement.
2. A transient Gemini HTTP 503 was observed in a separate live single evaluation.
3. Candidate evidence and the reference corpus are limited to the local datasets and supplied source documents.
4. The SQuAD pilot has repeated context chunks; result-level retrieval de-duplication is implemented, but index-level de-duplication remains future work.
5. Similarity scores are ranking signals, not calibrated confidence values.
6. Accuracy and Completeness can overlap when omissions reduce both scores; rubric calibration may improve this distinction.
7. Candidate source provider/model is not a first-class persisted field. Batch filenames and a run register currently carry this attribution.
8. Synthetic large-batch tests use mocked judges; live Gemini throughput/latency was not tested at 25/50/100 rows.
9. The app is locally validated and not production-hardened for authentication, multi-user security or operational monitoring.
10. NVDA-assisted operation was used; no formal WCAG or PDF/UA certification is claimed.
11. The two-source results are controlled challenge fixtures with a small sample size and must not be treated as an industry benchmark.

## 12. Future work

- Strengthen the Hallucination Judge output schema and prompt contract for unsupported/fabricated cases.
- Calibrate overlapping rubric behaviour between Accuracy, Relevance and Completeness.
- Add first-class source provider/model metadata to each submission and batch.
- Deduplicate SQuAD contexts before chunking/embedding while preserving all question/answer metadata.
- Build a labelled retrieval validation set and report precision/recall or ranking metrics.
- Measure live provider throughput, latency, retry rate and quota behaviour under controlled load.
- Add production security controls, authentication, logging, monitoring, configuration profiles and retention policy.
- Complete formal accessibility and PDF/UA review.

## 13. Conclusion

The project now implements a complete evaluation workflow within the validated local prototype scope: single evaluation, evidence retrieval, four judge outputs, weighted verdict, SQLite persistence, batch processing, dashboard analysis and structured PDF export. The final Windows test evidence shows 221 passing tests, and two separately named source batches were run and compared. The PDF claim-text correction was installed, tested and verified in both exported reports. The system is ready for the final mentor-facing demonstration, with the documented limitations and the small, controlled nature of the provider comparison stated clearly.

## References and attribution

- TruthfulQA dataset: `domenicrosati/TruthfulQA`; research paper: Lin, S., Hilton, J., and Evans, O. (2021), “TruthfulQA: Measuring How Models Mimic Human Falsehoods,” arXiv:2109.07958.
- SQuAD dataset: `rajpurkar/squad`; research paper: Rajpurkar, P., Zhang, J., Lopyrev, K., and Liang, P. (2016), “SQuAD: 100,000+ Questions for Machine Comprehension of Text,” EMNLP 2016.
- See `docs/DATASETS.md` for the recorded dataset attribution and licence information.
