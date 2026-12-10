# Test and Evidence Register

**Evidence date:** 10 December 2026

## 1. Automated tests

| Test group | Recorded result | Notes |
|---|---:|---|
| Full project suite | 221 passed, 1 warning, 4.15 s | Windows CMD screenshot after `python -m pytest --cache-clear -q`; zero failed tests. |
| Focused PDF suite | 18 passed, 0.89 s | `test_pdf_reports.py`, `test_pdf_recommendations.py`, `test_pdf_flagged_claims.py`, after claim-text fix V2. |
| Targeted end-to-end/storage/dashboard | 25 passed | Recorded during M4.3 verification; mocked evaluator calls in automated test path. |
| Strict CSV utility/regression suite | 18 passed | Parser handling for malformed, missing-column and row validation scenarios. |
| Synthetic batch sizes | 1, 25, 50, 100 rows | Automated fixtures use mocked judges; not live Gemini throughput tests. |

### Warning

The final full suite displayed one non-fatal Starlette deprecation warning: use of the HTTPX-based `TestClient` integration is deprecated in the installed stack. It did not fail any test. Dependency migration to the newer supported test-client integration is maintenance work.

## 2. Live single-evaluation evidence

- Correct photosynthesis response: all four dimensions 10/10; Pass; 100% coverage.
- Incomplete photosynthesis response: Relevance 5, Accuracy 4, Hallucination 10, Completeness 3; overall 5.45; Needs Improvement.
- Incorrect photosynthesis response: Relevance 1, Accuracy 1, Completeness 2; Hallucination Judge encountered HTTP 503; overall 1.33 on available scores; Fail and partial status.
- Watermelon-seed misconception with no manual reference answer/source: RAG retrieval status `retrieved`; evidence `KB-truthfulqa-truthfulqa-0-0`; scores 10/0/0/10; overall 4.50; Fail with critical contradiction override.
- Repeatability: two identical clean photosynthesis inputs each returned 10/10 across all four dimensions and Pass. This is a narrow controlled repeat check.

## 3. ChatGPT/GPT-6-labelled batch

- File: `m4_chatgpt_gpt6_captured_outputs.csv`
- Batch ID: `7f89d19a-5ef7-4f97-8760-0f084f77acf0`
- 4 rows; 3 completed; 1 partial; 0 failed/invalid.
- Pass 1; Needs Improvement 2; Fail 1.
- Averages: Relevance 5.50; Accuracy 5.25; Hallucination Safety 6.00; Completeness 5.75; Overall 5.71.
- Claim counts: 11 assessable; 4 flagged; 36.4% frequency.
- Case 4's Accuracy Judge marked the 5-grams-per-hour claim incorrect. Hallucination Judge output failed Pydantic validation, causing a partial result (75% score coverage). Do not report this as a successful Hallucination Judge detection.
- Final PDF: 22 pages; filename `m4_chatgpt_gpt6_captured_outputs_7f89d19a_evaluation_report.pdf`.

## 4. Gemini batch

- File: `m4_gemini_captured_outputs.csv`
- Batch ID: `c62f5431-7bc9-45ae-9afc-75e7362be545`
- 4 rows; all 4 completed; 0 partial; 0 failed/invalid.
- Pass 1; Needs Improvement 2; Fail 1.
- Averages: Relevance 5.50; Accuracy 5.25; Hallucination Safety 6.50; Completeness 7.75; Overall 6.24.
- Claim counts: 17 assessable; 6 flagged; 35.3% frequency.
- Case 4 claim `CLAIM-005` was classified `incorrect` by Accuracy and `insufficient_evidence` with finding type `unsupported` by Hallucination Safety. The PDF shows the exact claim text.
- Final PDF: 24 pages; filename `m4_gemini_captured_outputs_c62f5431_evaluation_report.pdf`.

## 5. PDF regression correction

The PDF exporter originally collected separate Hallucination `claim_assessments` and `hallucination_flags` recursively. Flag objects could contain only `claim_id`, while the actual wording lived in the assessment. This caused `Claim text unavailable` and duplicate entries. The corrected `_get_flagged_findings()` indexes claim wording across Hallucination/Accuracy assessment lists, resolves by claim ID, merges duplicate flags and keeps lowercase internal classifications for test compatibility.

- Four new flagged-claim regression cases were added.
- Focused report/recommendation/flagged-claim suite: 18 passed.
- Full project suite: 221 passed, one non-fatal warning.
- Regenerated 22-page ChatGPT and 24-page Gemini reports were inspected; the glucose claim and four/five contradicted claims appeared with claim IDs and evidence details.

## 6. Dashboard and saved-batch export checks

- ChatGPT batch filter selected and metrics matched the batch result page.
- Gemini batch filter selected and metrics matched the batch result page.
- Saved-batch report export selector showed the correct source file and batch ID for each provider/source set.
- Dashboard filters and drill-down were manually exercised with NVDA; no formal WCAG audit is claimed.

## 7. Evidence files in this package

- `evidence/chatgpt_batch_report.pdf`
- `evidence/gemini_batch_report.pdf`
- `evidence/chatgpt_benchmark.csv`
- `evidence/gemini_benchmark.csv`
- `evidence/gemini_capture_prompts.txt`
- `evidence/test_run_summary.txt`

No API key, `.env` file, or populated local submissions database is included.
