# Milestone 2 — Completion and Validation Report

**Project:** AI Response Validation System with Hallucination Detection Assistance  
**Milestone:** 2 — Judge Agents, Orchestration, Evidence Handling, and Benchmark Validation  
**Report date:** 4 December 2026  
**Status:** Implementation and approved-case live evaluation completed; one benchmark case remains pending manual review.

---

## 1. Executive Summary

Milestone 2 implemented and tested the three independent LLM judge agents, their orchestration and evaluation flow, persistence, and benchmark comparison workflow.

The final automated test run completed with **124 passed and 3 warnings**. The final resumed live run completed all **27 cases** in the remaining approved benchmark subset, producing **81 successful judge outputs** (27 cases × 3 judges).

Together with the earlier two-case pilot, all **29 manually approved cases** in the known 30-case shared benchmark have live evaluation outputs. **SQUAD-007** remains pending manual review and was excluded from approved-case comparisons.

The benchmark comparison is diagnostic rather than a calibrated measure of general model accuracy. It reports per-dimension score-range and status agreement, claim-level diagnostics, and a hallucination claim confusion matrix. It does not calculate an overall system score or final verdict.

## 2. Implemented Components

### 2.1 Independent judge agents

- **Relevance Judge** — evaluates how well the AI response addresses the submitted question.
- **Accuracy Judge** — evaluates factual claims against available reference evidence.
- **Hallucination Safety Judge** — classifies claims as supported, contradicted, or insufficient-evidence, and records relevant finding types and evidence references.

### 2.2 Orchestration and evaluation flow

- Orchestrates the three independent judge agents.
- Exposes evaluation functionality through the FastAPI backend.
- Supports evaluation submission and retrieval.
- Preserves judge-level outputs and errors independently.

### 2.3 Evidence and knowledge-base handling

- Supports a supplied source document as evaluation evidence.
- Supports retrieval from the reference knowledge base.
- Applies a configurable minimum similarity threshold to filter weak retrieval matches.
- Distinguishes insufficient evidence from a contradicted claim; absence from retrieved evidence is not treated as proof that a claim is false.

### 2.4 Persistence and user interface

- Stores evaluation submissions and results in SQLite.
- Provides a Streamlit submission and results interface.
- Presents independent judge results, scores/status, reasoning, and evidence information.

### 2.5 Benchmark runner and comparison diagnostics

- Uses a separate manual-review ledger to determine which benchmark cases are approved for comparison.
- Supports live benchmark runs, saved run output, checkpoints, and resume from earlier successful judge outputs.
- Saves partial results after judge attempts/cases and stops safely when a quota/rate-limit error is encountered.
- Reports score-range agreement, status matches, claim matches, missing/additional claims, classification mismatches, finding-type mismatches, and claim-text review flags.

## 3. Automated Test Results

**Final full-suite result: 124 passed, 0 failed, 3 warnings.**

The three warnings were deprecation warnings associated with the existing FastAPI/Starlette lifecycle and test-client dependencies. They did not cause test failures.

The focused HTTP retry and pacing test group also completed with **8 passed** after the legacy retry tests were made compatible with the pacing helper tests.

The final test run was local and did not make Gemini API calls.

## 4. Benchmark Inventory and Evaluation Coverage

The known shared benchmark file is `benchmarks/m2_shared_benchmark.json` and contains **30 cases**:

- SQuAD: 10 cases
- TruthfulQA: 10 cases
- Custom: 10 cases

The separate manual-review ledger contains **29 approved cases** and **one pending case, SQUAD-007**. The two pilot cases were `SQUAD-001` and `SQUAD-002`. The remaining 27 approved cases were run separately.

### 4.1 Final 27-case live run

- **Cases selected:** 27
- **Fully successful cases:** 27/27
- **Successful judge outputs:** 81/81
- **Missing judge outputs:** 0
- **Final run file:** `benchmarks/runs/m2_remaining_27_finalretry_20261204.json`
- **Final checkpoint:** `benchmarks/runs/m2_remaining_27_checkpoint_finalretry_20261204.json`

The run resumed from earlier saved results and reused successful judge outputs rather than intentionally repeating them. The final run output reported `Successful cases: 27/27`.

### 4.2 Overall approved-case coverage

- Pilot: 2 approved cases evaluated.
- Remaining run: 27 approved cases evaluated.
- Total manually approved cases with live outputs: **29/29**.
- Pending manual-review case: **SQUAD-007**.

No separate prepared 31-case benchmark input was found in the project inventory inspected during this work. The raw/processed SQuAD and TruthfulQA dataset files are source datasets, not by themselves additional manually approved benchmark cases. Any additional 31-case requirement would need a separate, identifiable benchmark input and approval ledger before it can be counted or evaluated.

## 5. Final Comparison Results for the Remaining 27 Cases

The final comparison command compared the completed 27-case run against the approved labels in `benchmarks/m2_remaining_27_ledger.json`.

### 5.1 Relevance

- Cases compared: **27**
- Scores in expected range: **17/27**
- Status matches: **27/27**
- Claim comparisons: **0** (not a claim-level dimension in this report)
- Missing expected claims: 0
- Additional actual claims: 0
- Classification mismatches: 0
- Finding-type mismatches: 0
- Claim-text mismatches: 0

### 5.2 Accuracy

- Cases compared: **27**
- Scores in expected range: **21/27**
- Status matches: **24/27**
- Claim matches: **23/25**
- Missing expected claims: **2**
- Additional actual claims: **4**
- Classification mismatches: **2**
- Finding-type mismatches: **0**
- Claim-text mismatches: **15**

### 5.3 Hallucination Safety

- Cases compared: **27**
- Scores in expected range: **20/27**
- Status matches: **25/27**
- Claim matches: **26/27**
- Missing expected claims: **0**
- Additional actual claims: **2**
- Classification mismatches: **1**
- Finding-type mismatches: **2**
- Claim-text mismatches: **11**

### 5.4 Hallucination claim confusion matrix

| Metric | Count |
|---|---:|
| True positive | 9 |
| False positive | 1 |
| True negative | 17 |
| False negative | 0 |

Derived descriptive values from this matrix:

- Precision: **90.00%** (9 / (9 + 1))
- Recall: **100.00%** (9 / (9 + 0))
- Specificity: **94.44%** (17 / (17 + 1))
- Accuracy: **96.30%** ((9 + 17) / 27)

These values describe this particular claim-level comparison only. They are not calibrated estimates of performance on unseen data and should not be presented as a general accuracy guarantee.

## 6. Interpretation and Items for Human Review

The comparison report indicates strong status agreement in this 27-case subset, but it also identifies differences that require human interpretation:

- Accuracy has two missing expected claims, four additional actual claims, two classification mismatches, and 15 claim-text differences.
- Hallucination has two additional actual claims, one classification mismatch, two finding-type mismatches, and 11 claim-text differences.
- The hallucination claim confusion matrix includes one false positive.
- Example claim-text diagnostics include `CUSTOM-008` (expected: “Solid is a classical state of matter.”; actual: “Solid.”) and `CUSTOM-009` (the Mars claims differ mainly in punctuation in the displayed diagnostics).

Claim-text differences are diagnostics for review, not automatically classification errors. Additional actual claims are reported separately because benchmark annotations are not assumed to be exhaustive. The false positive and all classification/finding-type mismatches should be inspected against the underlying question, response, and supplied evidence before changing approved labels or judging the model output.

## 7. API Quota and Reliability Lessons

During the initial live benchmark attempts, Gemini requests encountered quota/rate-limit and temporary high-demand responses. The inspected Google AI Studio dashboard showed the configured `GEMINI_JUDGE_MODEL` as `gemini-3.5-flash-lite`, with peak usage over the selected one-day period of:

- RPM: **21 / 15**
- TPM: **13.93K / 250K**
- RPD: **32 / 500**

The application’s three judge agents share `backend/agents/gemini_http.py` for HTTP requests. The helper’s retryable status set covered 408, 500, 502, 503, and 504; HTTP 429 was deliberately returned to the caller so the benchmark runner could stop and checkpoint instead of repeatedly retrying an exhausted quota. A five-second minimum request-pacing mechanism was added to reduce the likelihood of exceeding the configured model RPM. The benchmark runner’s resume behaviour preserved successful judge outputs and attempted only missing dimensions.

The completed final 27-case run demonstrates that the resumed evaluation completed after pacing was introduced. This does not guarantee that future requests will never receive 429 or 503 responses; API capacity and rate limits can vary.

## 8. Important Limitations

1. Only cases approved in the separate manual-review ledger are included in the approved-case comparison.
2. `SQUAD-007` remains pending manual review and was not included in approved-case comparisons.
3. The shared benchmark JSON’s in-file `label_status` values showed draft status in the validation output, while the separate review ledger was used by the runner to select the approved cases. This metadata inconsistency should be reconciled so future readers do not mistake the shared file’s draft field for the approval source.
4. Score-range agreement is not a calibrated accuracy metric.
5. Hallucination confusion-matrix counts are based on the comparison’s claim-ID matching rules and are not a standalone measure of generalization.
6. Additional actual claims are reported separately and are not automatically counted as false positives because annotations may not be exhaustive.
7. Claim-text differences are human-review diagnostics, not automatic classification errors.
8. No overall system score or final verdict is calculated by the comparison runner.
9. The project inventory inspected for this report contained a 30-case shared benchmark, not a separate 61-case or 58-case benchmark with 31 additional prepared cases. Additional cases should only be added after their source file and manual-review labels are identified and checked.

## 9. Key Evidence Files

### Benchmark inputs and review

- `benchmarks/m2_shared_benchmark.json`
- `benchmarks/m2_manual_review_ledger.json`
- `benchmarks/m2_remaining_27_benchmark.json`
- `benchmarks/m2_remaining_27_ledger.json`

### Final live run and checkpoint

- `benchmarks/runs/m2_remaining_27_finalretry_20261204.json`
- `benchmarks/runs/m2_remaining_27_checkpoint_finalretry_20261204.json`

### Earlier runs retained for audit trail

- `benchmarks/runs/m2_validation_pilot_2_20261203.json`
- `benchmarks/runs/m2_remaining_27_20261203.json`
- `benchmarks/runs/m2_remaining_27_resumed_20261204.json`
- `benchmarks/runs/m2_remaining_27_checkpoint_rpmfix_20261204.json`

### Comparison outputs

- The latest comparison JSON is saved in `benchmarks/runs/` with a `comparison-*.json` filename. Use the most recently generated comparison file for the final 27-case comparison.
- `benchmarks/runs/m2_remaining_27_comparison_20261204.txt` is an earlier comparison capture and should not be mistaken for the final retry comparison.

### Documentation

- `docs/BENCHMARK_SPECIFICATION.md`
- `docs/DATASETS.md`
- `docs/MILESTONE_2_COMPLETION_REPORT.md` (replace with this final report)

## 10. Milestone 2 Completion Assessment

**Implementation:** Complete.  
**Automated tests:** Complete — 124 passed, 3 warnings.  
**Approved-case live evaluation:** Complete for 29/29 approved cases (2 pilot + 27 remaining).  
**Final 27-case comparison:** Generated, with the metrics and limitations recorded above.  
**Manual review:** One benchmark case (`SQUAD-007`) and the comparison diagnostics listed in Section 6 remain review items.

Milestone 2 engineering and approved-case execution can now be treated as complete for transition planning to Milestone 3, provided the pending manual-review item and comparison diagnostics remain visible as follow-up validation work. Do not describe the benchmark as 30/30 manually approved or claim perfect model accuracy.

---

**Recommended next step:** Begin Milestone 3 planning while retaining the outstanding human-review items as explicit follow-up tasks. Commit and push the final report and code changes to GitHub only after the team confirms the local working tree and desired files to include.
