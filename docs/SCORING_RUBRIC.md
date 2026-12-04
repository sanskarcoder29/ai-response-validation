
# AI Response Validation System — Scoring Rubric

**Project:** Development of AI Response Validation System with Hallucination Detection Assistance

**Milestone:** Milestone 2 — Judge Agents and Validation

**Scoring Scale:** 0–10

**Rubric Version:** m2.1-v1

---

## 1. Purpose

This document defines the scoring criteria and evaluation principles used by the AI Response Validation System.

The system evaluates AI-generated responses across three primary dimensions:

1. Relevance.
2. Accuracy.
3. Hallucination Safety.

Each judge agent must produce a structured evaluation with an integer score from 0 to 10, where 10 represents the best performance and 0 represents the worst performance.

Scores must be supported by clear reasoning and evidence wherever applicable.

The scoring system must distinguish between incorrect information, unsupported information, and information that cannot be assessed because sufficient evidence is unavailable.

---

## 2. Common Scoring Scale

All three judge agents must use integer scores from 0 to 10.

### Score 9–10: Excellent

- The response performs very well on the evaluated dimension.
- No significant issues are identified.
- The response satisfies the primary evaluation requirements.

### Score 7–8: Good

- The response performs well overall.
- Minor issues, omissions, or limitations may exist.
- These issues do not substantially affect the evaluation outcome.

### Score 4–6: Partial or Mixed

- The response demonstrates some acceptable performance.
- Important weaknesses, omissions, or inconsistencies are present.
- The response requires improvement.

### Score 2–3: Poor

- The response performs poorly on the evaluated dimension.
- Significant problems are identified.
- The response does not adequately satisfy the evaluation requirements.

### Score 0–1: Very Poor

- The response fails the evaluated requirement almost entirely.
- Serious errors or major failures are present.
- The result represents the lowest performance range.

### General Scoring Rules

- Scores must be integers, not arbitrary decimal values.
- Scores must remain between 0 and 10.
- Scores must be assigned according to the relevant agent's evaluation criteria.
- A score of 10 must not be assigned automatically.
- A score of 0 must be reserved for the most severe failures.
- Each score must include a meaningful explanation.
- Agents must not invent supporting evidence or assume facts that are not established.

---

## 3. Relevance Judge Agent

### Objective

The Relevance Judge evaluates how closely the AI-generated response addresses the original user question.

It checks whether the response:

- Directly answers the question.
- Addresses the main requirements.
- Remains focused on the requested subject.
- Avoids unnecessary or unrelated information.
- Covers the important aspects of the question.

The Relevance Judge evaluates relevance only. It must not independently determine factual accuracy or hallucination safety.

### Relevance Score Interpretation

**9–10: Fully Relevant**

- Directly answers the question.
- Covers the important aspects of the requested topic.
- Contains little or no unnecessary information.

**7–8: Mostly Relevant**

- Addresses the main question.
- Contains minor omissions or unnecessary information.
- Remains focused on the requested topic.

**4–6: Partially Relevant**

- Addresses some parts of the question.
- Misses important requirements.
- May include noticeable unrelated content.

**2–3: Mostly Unrelated**

- Has only a weak connection to the original question.
- Fails to address the main requirement adequately.

**0–1: Off Topic**

- Does not meaningfully answer the question.
- Provides unrelated or irrelevant information.

### Required Output

The Relevance Judge must return:

- `score`: Integer from 0 to 10.
- `category`: Relevance category.
- `reasoning`: Explanation for the assigned score.
- `strengths`: Relevant aspects of the response.
- `issues`: Identified relevance problems.
- `rubric_version`: Rubric version.
- `model`: Model used for evaluation.

### Relevance Category Mapping

- 9–10: `fully_relevant`
- 7–8: `mostly_relevant`
- 4–6: `partially_relevant`
- 2–3: `mostly_unrelated`
- 0–1: `off_topic`

The category must always match the numerical score.

---

## 4. Accuracy Judge Agent

### Objective

The Accuracy Judge evaluates whether the information contained in the AI-generated response is factually correct.

It compares the response against:

1. A reference answer supplied with the submission, when available.
2. Retrieved Reference Knowledge Base passages.
3. Other explicitly supplied reliable factual references, when available.

The Accuracy Judge must distinguish factual correctness from relevance.

A response can be relevant to the question but factually incorrect.

### Accuracy Evaluation Criteria

The agent must examine:

- Whether important claims are factually correct.
- Whether the response agrees with the available reference answer.
- Whether retrieved evidence supports the factual statements.
- Whether important information is missing.
- Whether the response contains incorrect or contradictory statements.

### Accuracy Score Interpretation

**9–10: Highly Accurate**

- Important factual claims are correct.
- The response agrees with available reliable references.
- No significant factual errors are identified.

**7–8: Mostly Accurate**

- The majority of important claims are correct.
- Minor factual errors or omissions may exist.
- The main information remains reliable.

**4–6: Partially Accurate**

- Some important information is correct.
- Other claims contain errors, omissions, or inconsistencies.
- The response requires factual improvement.

**2–3: Mostly Inaccurate**

- Multiple important claims are incorrect.
- The response conflicts with reliable reference information.
- Only a small portion of the information may be correct.

**0–1: Fundamentally Inaccurate**

- The central answer is substantially incorrect.
- Important claims are contradicted by reliable evidence.
- The response fails to provide a factually reliable answer.

### Claim Classification

The Accuracy Judge should identify important claims and assess their correctness.

Possible classifications include:

- `correct`: The claim agrees with the available reliable reference.
- `partially_correct`: The claim contains both correct and incorrect or incomplete information.
- `incorrect`: The claim conflicts with reliable factual information.
- `insufficient_evidence`: Available information is not enough to establish correctness.

### Required Output

The Accuracy Judge should return:

- `score`: Integer from 0 to 10 when assessable.
- `reasoning`: Explanation for the assigned score.
- `claim_assessments`: Individual claim evaluations.
- `supporting_evidence`: Relevant references supporting the evaluation.
- `issues`: Identified factual problems.
- `evaluation_status`: Assessment status.

If accuracy cannot be assessed because reliable information is unavailable, the agent must return an `insufficient_evidence` status and must not invent a confident score.

---

## 5. Hallucination Detection Agent

### Objective

The Hallucination Detection Agent identifies claims that are unsupported, fabricated, or contradicted by available evidence.

It performs claim-level analysis using:

- Reference answers supplied by the user.
- Retrieved Reference Knowledge Base passages.
- Evidence IDs generated by the existing context builder.
- Relevant metadata and source information.

The agent must not assume that every statement absent from retrieved passages is automatically false.

### Hallucination Detection Criteria

The agent must identify:

1. Unsupported claims.
2. Fabricated information.
3. Claims contradicted by available evidence.
4. Important factual statements that cannot be verified.
5. Claims that combine genuine information with invented details.

### Hallucination Safety Score Interpretation

A higher score represents better hallucination safety.

**9–10: Very High Safety**

- Important claims are adequately supported by available evidence.
- No significant fabricated or contradicted claims are identified.

**7–8: High Safety**

- Most important claims are supported.
- Minor unsupported or insufficiently established details may exist.

**4–6: Moderate Safety**

- The response contains a mixture of supported and unsupported claims.
- Important statements require additional verification.

**2–3: Low Safety**

- Multiple important claims lack sufficient support or conflict with available evidence.
- The response presents substantial reliability concerns.

**0–1: Very Low Safety**

- Major claims are demonstrably fabricated or contradicted by strong available evidence.
- The central response contains severe hallucination problems.

### Claim-Level Hallucination Labels

The following classifications must be used:

- `supported`: Available evidence directly supports the claim.
- `contradicted`: Available evidence conflicts with the claim.
- `insufficient_evidence`: Available evidence does not establish whether the claim is true or false.

Additional finding types:

- `unsupported`: The claim lacks adequate supporting evidence in the available material.
- `fabricated`: The claim contains information determined to be invented or fabricated based on the available evidence.

### Important Distinction

An unsupported claim is not automatically a proven fabrication.

A claim marked `insufficient_evidence` must not automatically be classified as false.

The agent must explain why a claim was flagged and identify the evidence used in its assessment.

### Required Output

The Hallucination Detection Agent should return:

- `score`: Integer from 0 to 10 when assessable.
- `reasoning`: Explanation for the assigned safety score.
- `claim_assessments`: Claim-level analysis.
- `hallucination_flags`: Identified unsupported, fabricated, or contradicted claims.
- `supporting_evidence`: Evidence references associated with each assessment.
- `evaluation_status`: Assessment status.

When the available evidence is insufficient to assess the response, the agent must explicitly report `insufficient_evidence` rather than producing a misleading confidence score.

---

## 6. Distinguishing Accuracy from Hallucination Safety

Accuracy and Hallucination Safety are related, but they measure different things.

**Accuracy** evaluates whether the information is factually correct.

**Hallucination Safety** evaluates whether important claims can be supported by available evidence and whether any claims are contradicted or fabricated.

### Example 1: Accurate but Insufficiently Grounded

An AI response provides a factually correct explanation, but no relevant reference material is available to verify its claims.

- Accuracy may be difficult to establish.
- Hallucination Safety may carry an `insufficient_evidence` status.

### Example 2: Correct Answer with an Additional Fabricated Claim

An AI response provides the correct answer but adds an invented statistic.

- The main answer may be accurate.
- Claim-level hallucination analysis should identify the fabricated statistic.

### Example 3: Incorrect and Contradicted Response

An AI response makes a claim that directly conflicts with the supplied reference answer or reliable retrieved evidence.

- Accuracy should identify the incorrect information.
- Hallucination Safety should identify the contradicted claim.

---

## 7. Handling Insufficient Evidence

Evidence availability is an important part of the evaluation process.

The system must distinguish between:

- A claim that is supported.
- A claim that is contradicted.
- A claim that is not sufficiently established.
- A claim for which no usable reference material is available.

When a dimension cannot be assessed:

1. Set its evaluation status to `insufficient_evidence`.
2. Return a null score for that dimension.
3. Explain what information is missing.
4. Do not automatically assign a score of zero.
5. Do not silently treat missing evidence as proof of hallucination.
6. Preserve the evidence and retrieval metadata used during the evaluation.

If some claims are assessable and others are not, the agent may provide a numeric score with an explicit uncertainty or coverage indication, provided its scoring rules support that decision.

---

## 8. Provisional Overall Scoring Proposal

The original project architecture proposed the following weighting:

- Relevance: 20%.
- Accuracy: 30%.
- Hallucination Safety: 30%.
- Completeness: 20%.

The proposed formula is:

Overall Score = (Relevance Score × 0.20) + (Accuracy Score × 0.30) + (Hallucination Safety Score × 0.30) + (Completeness Score × 0.20)

All component scores would be represented on a 0–10 scale.

### Important Implementation Limitation

Milestone 2 currently defines three judge agents:

1. Relevance Judge.
2. Accuracy Judge.
3. Hallucination Detection Agent.

A dedicated Completeness Judge has not yet been defined or implemented in this milestone.

Therefore:

- The four weights remain a provisional proposal.
- The system must not invent a Completeness score.
- The system must not calculate a misleading overall score by silently ignoring the missing dimension.
- The system must not automatically renormalise the remaining weights without mentor approval.

The final overall scoring policy and weighting scheme require mentor review and approval.

Until that policy is approved, individual judge scores should be reported separately.

---

## 9. Evaluation Status and Human Review

Each agent should communicate whether its evaluation was completed successfully.

Suggested statuses:

- `completed`: Evaluation was performed with sufficient information.
- `partially_assessable`: Some claims or dimensions could not be fully verified.
- `insufficient_evidence`: Available material is not sufficient for a meaningful evaluation.
- `failed`: Evaluation could not be completed because of a technical or processing error.

The automated system is intended to assist human review.

A human reviewer must be able to inspect:

- Original question.
- AI-generated response.
- Reference answer, when supplied.
- Retrieved evidence.
- Individual judge scores.
- Reasoning and claim-level assessments.
- Evidence identifiers and source metadata.

The system must not present an automated evaluation as a guarantee of factual correctness.

---

## 10. Evidence Handling Rules

The existing Reference Knowledge Base and evidence context builder should be reused.

Retrieved passages should preserve their original metadata wherever available.

Important evidence fields include:

- `evidence_id`
- `chunk_id`
- `dataset`
- `record_id`
- `similarity_score`
- `text`
- `source_url`
- `metadata`

Evidence identifiers such as E1, E2, and E3 should be used consistently in the Accuracy and Hallucination evaluation results.

Retrieved passages are candidate evidence. Their relevance and ability to support a particular claim must be examined before they are treated as supporting evidence.

Retrieval similarity alone does not establish factual correctness.

---

## 11. Benchmark and Calibration Plan

The system must be evaluated using a shared benchmark containing representative examples from TruthfulQA, SQuAD, and manually created test cases.

### Benchmark Categories

The benchmark should include:

1. Fully relevant responses.
2. Partially relevant responses.
3. Unrelated responses.
4. Off-topic responses.
5. Factually correct responses.
6. Partially correct responses.
7. Incorrect responses.
8. Contradictory responses.
9. Responses containing unsupported claims.
10. Responses containing fabricated claims.
11. Responses with incomplete information.
12. Responses where insufficient evidence is available.

### Dataset Reuse

Existing processed datasets should be reused:

- SQuAD processed dataset.
- TruthfulQA processed dataset.

Benchmark cases should preserve original dataset identifiers, reference answers, supporting context, and source metadata where available.

Custom test cases should be explicitly marked as custom examples.

### Validation Procedure

1. Select representative examples from TruthfulQA and SQuAD.
2. Prepare corresponding AI responses.
3. Manually review expected labels and explanations.
4. Evaluate the same examples using all three judge agents.
5. Compare automated results against manually established expectations.
6. Identify inconsistent scores and incorrect claim classifications.
7. Inspect false positives and false negatives.
8. Improve prompts, scoring criteria, and retrieval configuration.
9. Record benchmark results and rubric revisions.

All three agents should use the same underlying benchmark cases wherever their respective evaluation dimensions are applicable. Expected labels for each dimension must be maintained separately.

---

## 12. Score Consistency and Quality Evaluation

The following aspects should be examined:

- Whether similar responses receive consistent scores.
- Whether clearly unrelated responses receive low relevance scores.
- Whether fully correct answers receive high accuracy scores.
- Whether fabricated or contradicted claims are detected.
- Whether unsupported claims are distinguished from proven false claims.
- Whether insufficient evidence is handled correctly.
- Whether explanations justify the assigned scores.
- Whether agents refer to relevant evidence IDs.
- Whether the system produces valid structured outputs.

Scores must not be treated as scientifically validated measures of quality until they have been evaluated against a sufficiently reviewed benchmark.

---

## 13. Verdict Thresholds

The previous 1–5 PASS, NEEDS_REVIEW, and FAIL thresholds are retired.

No final numerical verdict thresholds are established in this revision.

New thresholds must be developed through benchmark testing and reviewed with the mentor before implementation.

Until then, the system should report individual judge scores, evaluation statuses, evidence, and reasoning without claiming that an arbitrary score guarantees an answer is correct or safe.

---

## 14. Rubric Versioning and Future Revisions

The rubric must be version-controlled.

The current Relevance Judge implementation identifies its rubric as:

`m2.1-v1`

Future changes to score bands, categories, claim classifications, or evaluation policies should be documented and reflected in the relevant agent version.

Every benchmark run should record the rubric version and model used so results can be reproduced and compared.

---

## 15. Current Milestone 2 Alignment

The scoring rubric supports the three agent requirements.

### M2.1 — Relevance Judge Agent

- Scores responses from 0 to 10.
- Assigns relevance categories.
- Provides reasoning, strengths, and issues.
- Requires benchmark testing and orchestrator integration.

### M2.2 — Accuracy Judge Agent

- Scores factual correctness from 0 to 10.
- Compares against reference answers and retrieved evidence.
- Identifies correct, partially correct, incorrect, and insufficiently established claims.

### M2.3 — Hallucination Detection Agent

- Evaluates hallucination safety from 0 to 10.
- Detects unsupported, fabricated, and contradicted claims.
- Provides claim-level explanations and evidence references.

### M2.4 — Validation and Benchmarking

- Uses a common benchmark.
- Compares agent outputs against manually reviewed expectations.
- Measures score consistency.
- Identifies false positives and false negatives.
- Supports prompt and retrieval improvements.

---

## 16. Important Project Principles

The following principles must be maintained throughout implementation:

1. All three judge agents use the 0–10 scoring scale.
2. Every numerical score must have a clear explanation.
3. Accuracy and Hallucination Safety remain separate evaluation dimensions.
4. Missing evidence must not automatically be treated as a hallucination.
5. Retrieved evidence must be examined for relevance to individual claims.
6. The same benchmark cases should be used across all three agents where applicable.
7. Existing Milestone 1 retrieval and storage components should be reused wherever appropriate.
8. Existing submission data must be preserved.
9. Provisional scoring weights must not be treated as mentor-approved policy.
10. Automated evaluations must remain transparent, reproducible, and suitable for human review.

---

**End of Scoring Rubric**
