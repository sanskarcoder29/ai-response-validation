# Current Scoring Rubric and Verdict Policy

**Current verdict rubric:** `m3.2-v1`
**Score scale:** 0–10 per judge

## 1. Dimensions

1. **Relevance (20%)** — how well the response answers the question and follows requested scope.
2. **Factual Accuracy (30%)** — factual claims against the reference answer and evidence.
3. **Completeness (25%)** — whether each requirement is addressed, partially addressed or missing.
4. **Hallucination Safety (25%)** — support/contradiction/insufficient evidence across claims.

## 2. Judge-level semantics

- Relevance, Accuracy, Hallucination Safety and Completeness return a 0–10 score when assessable, with reasoning and structured findings.
- Accuracy claim labels include correct, partially correct, incorrect and insufficient evidence.
- Hallucination claim assessment distinguishes supported, contradicted and insufficient evidence. Finding types include unsupported, fabricated and contradicted when the structured response satisfies the agent schema.
- Completeness statuses are addressed, partially addressed and missing. It evaluates coverage, not factual correctness.
- A missing score is unavailable, not zero. An insufficient-evidence status is not equivalent to a false claim.

## 3. Weighted score

For available numeric dimension scores:

`overall_score = sum(score[d] * weight[d] for available d) / sum(weight[d] for available d)`

`score_coverage = sum(weight[d] for available numeric d)`

If all four dimensions are available, coverage is 100%. If one or more dimensions are unavailable, the displayed weighted score is normalized over available dimensions and coverage is less than 100%.

## 4. Verdict thresholds

- **Pass:** weighted score >= 8.0 and full coverage.
- **Needs Improvement:** weighted score >= 5.0 and < 8.0; or score coverage is incomplete and a Pass is withheld.
- **Fail:** weighted score < 5.0; or critical-risk hallucination/contradiction override.

A Hallucination Safety score from 0 through 2 is treated as critical risk. Evidence-backed contradicted/fabricated findings from the Hallucination Judge can trigger an unconditional Fail. Accuracy `incorrect` claims are listed as major issues but do not alone trigger the critical override unless reflected in the Hallucination Judge's qualifying finding logic.

## 5. Version information

- Relevance Judge: `m2.1-v1`.
- Accuracy Judge: `m2.1-v1`.
- Hallucination Safety Judge: `m2.1-v1`.
- Completeness Judge: `m3.1-v1`.
- Verdict Agent: `m3.2-v1`.

The default judge model in source is `gemini-3.8-flash`; `GEMINI_JUDGE_MODEL` may override it. Actual historic run model configuration should not be inferred unless recorded in that run's output/environment.

## 6. Interpretation cautions

These are project-specific weights, score bands and thresholds. They are not a universal industry standard and are not stated as mentor-approved policy. Model-generated scores are advisory. Similarity scores are not confidence percentages. Missing evidence should be reported as insufficient or unavailable rather than treated as proof of falsity.
