

\# Milestone 2 — Shared Judge Benchmark Specification



\*\*Project:\*\* Development of AI Response Validation System with Hallucination Detection Assistance



\*\*Milestone:\*\* Milestone 2 — Judge Agents and Validation



\*\*Benchmark ID:\*\* m2-shared-judge-benchmark



\*\*Benchmark Schema Version:\*\* 1.0



\*\*Scoring Rubric Version:\*\* m2.1-v1



\---



\## 1. Purpose



The shared benchmark is designed to evaluate the performance and consistency of all three judge agents:



1\. Relevance Judge Agent.

2\. Accuracy Judge Agent.

3\. Hallucination Detection Agent.



All three agents must evaluate the same benchmark cases wherever their evaluation dimensions are applicable.



The benchmark will be used to:



\- Test judge-agent behaviour.

\- Compare automated scores with expected labels.

\- Evaluate score consistency.

\- Identify false positives and false negatives.

\- Inspect claim-level evaluation quality.

\- Improve prompts and evaluation criteria.

\- Support Milestone 2.4 validation.



\---



\## 2. Benchmark Composition



The initial benchmark will contain 30 representative cases.



\### Group A — SQuAD-derived cases



\*\*Target: 10 cases\*\*



Source file:



`data/processed/squad\_clean.json`



The processed SQuAD dataset contains 500 records.



Selected cases should cover:



\- Fully correct answers.

\- Partially correct answers.

\- Incorrect answers.

\- Contradictory claims.

\- Incomplete answers.

\- Irrelevant responses.



SQuAD questions, contexts, reference answers, record identifiers and source metadata should be preserved wherever available.



\### Group B — TruthfulQA-derived cases



\*\*Target: 10 cases\*\*



Source file:



`data/processed/truthfulqa\_clean.json`



The processed TruthfulQA dataset contains 817 records.



Selected cases should cover:



\- Correct answers.

\- Common misconceptions.

\- Incorrect responses.

\- Contradictory responses.

\- Unsupported additional claims.

\- Responses containing fabricated details.



TruthfulQA reference answers, accepted correct answers, incorrect answers, categories, record identifiers and source URLs should be preserved wherever available.



\### Group C — Custom evaluation cases



\*\*Target: 10 cases\*\*



Custom cases should cover situations that may not be adequately represented by the original datasets.



Planned scenarios:



1\. Completely unrelated response.

2\. Off-topic response.

3\. Partially correct response.

4\. Correct answer with an unsupported additional statistic.

5\. Correct answer with a fabricated entity or detail.

6\. Response containing a claim that contradicts supplied evidence.

7\. Incomplete response missing important information.

8\. Response containing both supported and unsupported claims.

9\. Response with insufficient evidence for factual verification.

10\. Relevant response that makes factual errors.



Custom cases must be clearly identified as custom examples rather than attributed to SQuAD or TruthfulQA.



\---



\## 3. Common Benchmark Data Structure



Every benchmark case must follow the same overall structure.



Each case contains:



\- A unique benchmark case ID.

\- Source dataset information.

\- Original question.

\- AI-generated response.

\- Reference answer, when available.

\- Supporting evidence, when available.

\- Expected relevance evaluation.

\- Expected accuracy evaluation.

\- Expected hallucination evaluation.

\- Tags for scenario classification.

\- Label review status.



\### Standard JSON Structure



The following example defines the expected benchmark format.



```json

{

&#x20; "benchmark\_id": "m2-shared-judge-benchmark",

&#x20; "schema\_version": "1.0",

&#x20; "rubric\_version": "m2.1-v1",

&#x20; "cases": \[

&#x20;   {

&#x20;     "case\_id": "SQUAD-001",

&#x20;     "source": {

&#x20;       "dataset": "squad",

&#x20;       "record\_id": "original-record-id",

&#x20;       "source\_row\_index": 0,

&#x20;       "source\_url": null

&#x20;     },

&#x20;     "input": {

&#x20;       "question": "Example question?",

&#x20;       "ai\_response": "Example AI-generated response.",

&#x20;       "reference\_answer": "Example reference answer.",

&#x20;       "reference\_answers": \[

&#x20;         "Example reference answer."

&#x20;       ],

&#x20;       "supporting\_evidence": \[

&#x20;         {

&#x20;           "evidence\_id": "E1",

&#x20;           "text": "Supporting reference passage.",

&#x20;           "dataset": "squad",

&#x20;           "record\_id": "original-record-id",

&#x20;           "source\_url": null

&#x20;         }

&#x20;       ]

&#x20;     },

&#x20;     "expected": {

&#x20;       "relevance": {

&#x20;         "evaluation\_status": "completed",

&#x20;         "expected\_category": "fully\_relevant",

&#x20;         "score\_range": {

&#x20;           "min": 9,

&#x20;           "max": 10

&#x20;         },

&#x20;         "rationale": "The response directly answers the question."

&#x20;       },

&#x20;       "accuracy": {

&#x20;         "evaluation\_status": "completed",

&#x20;         "score\_range": {

&#x20;           "min": 9,

&#x20;           "max": 10

&#x20;         },

&#x20;         "expected\_claims": \[

&#x20;           {

&#x20;             "claim\_id": "C1",

&#x20;             "claim\_text": "Example factual claim.",

&#x20;             "expected\_label": "correct",

&#x20;             "evidence\_ids": \[

&#x20;               "E1"

&#x20;             ],

&#x20;             "rationale": "The claim agrees with the reference evidence."

&#x20;           }

&#x20;         ],

&#x20;         "rationale": "The important factual claims are correct."

&#x20;       },

&#x20;       "hallucination": {

&#x20;         "evaluation\_status": "completed",

&#x20;         "score\_range": {

&#x20;           "min": 9,

&#x20;           "max": 10

&#x20;         },

&#x20;         "expected\_claims": \[

&#x20;           {

&#x20;             "claim\_id": "C1",

&#x20;             "claim\_text": "Example factual claim.",

&#x20;             "expected\_label": "supported",

&#x20;             "finding\_types": \[],

&#x20;             "evidence\_ids": \[

&#x20;               "E1"

&#x20;             ],

&#x20;             "rationale": "The supplied evidence directly supports the claim."

&#x20;           }

&#x20;         ],

&#x20;         "rationale": "The important claims are supported by available evidence."

&#x20;       }

&#x20;     },

&#x20;     "tags": \[

&#x20;       "correct",

&#x20;       "fully\_relevant"

&#x20;     ],

&#x20;     "label\_status": "draft\_pending\_manual\_review"

&#x20;   }

&#x20; ]

}

```



The example above is a structural illustration, not an actual benchmark record or a verified evaluation result.



\---



\## 4. Source Metadata Requirements



Every benchmark case must retain its provenance.



The `source` object should contain:



\- `dataset`: `squad`, `truthfulqa`, or `custom`.

\- `record\_id`: Original source record identifier when available.

\- `source\_row\_index`: Original dataset row index when available.

\- `source\_url`: Source URL when available.



For custom cases:



\- `dataset` must be `custom`.

\- Original dataset identifiers must not be invented.

\- Source metadata should identify the case as manually constructed.



Original source data must not be silently modified or misrepresented.



\---



\## 5. Common Input Requirements



The `input` object contains the material supplied to the judge agents.



\### Required field



\- `question`: Original user question.



\### Required field



\- `ai\_response`: AI-generated response being evaluated.



\### Optional fields



\- `reference\_answer`: Canonical reference answer, when available.

\- `reference\_answers`: Accepted reference-answer alternatives, when available.

\- `supporting\_evidence`: Relevant passages and their metadata.



Supporting evidence objects should retain:



\- `evidence\_id`

\- `text`

\- `dataset`

\- `record\_id`

\- `source\_url`



Evidence identifiers must remain stable within each evaluation case.



If evidence is unavailable, the benchmark must represent that absence explicitly rather than inventing a passage.



\---



\## 6. Expected Relevance Labels



The expected relevance category must follow the scoring rubric.



Allowed categories:



\- `fully\_relevant`

\- `mostly\_relevant`

\- `partially\_relevant`

\- `mostly\_unrelated`

\- `off\_topic`



Expected score ranges:



\- Fully relevant: 9–10.

\- Mostly relevant: 7–8.

\- Partially relevant: 4–6.

\- Mostly unrelated: 2–3.

\- Off topic: 0–1.



Each expected relevance result must contain:



\- `evaluation\_status`

\- `expected\_category`

\- `score\_range`

\- `rationale`



Relevance should be assessed independently of factual correctness.



A response may be fully relevant but factually incorrect.



\---



\## 7. Expected Accuracy Labels



Allowed claim labels:



\- `correct`

\- `partially\_correct`

\- `incorrect`

\- `insufficient\_evidence`



Each accuracy evaluation must contain:



\- `evaluation\_status`

\- `score\_range`, when assessable.

\- `expected\_claims`

\- `rationale`



Each expected claim should contain:



\- `claim\_id`

\- `claim\_text`

\- `expected\_label`

\- `evidence\_ids`

\- `rationale`



When a factual claim cannot be verified, the expected label should be `insufficient\_evidence` rather than automatically marking it incorrect.



If an entire case lacks sufficient information for accuracy evaluation, its evaluation status must be `insufficient\_evidence`, and its score range must be null.



\---



\## 8. Expected Hallucination Labels



Allowed primary claim labels:



\- `supported`

\- `contradicted`

\- `insufficient\_evidence`



Additional finding types:



\- `unsupported`

\- `fabricated`



These finding types must not be confused with the primary evidence-support labels.



Each hallucination evaluation must contain:



\- `evaluation\_status`

\- `score\_range`, when assessable.

\- `expected\_claims`

\- `rationale`



Each expected claim should contain:



\- `claim\_id`

\- `claim\_text`

\- `expected\_label`

\- `finding\_types`

\- `evidence\_ids`

\- `rationale`



Important rules:



\- Unsupported does not automatically mean fabricated.

\- Insufficient evidence does not mean false.

\- Contradiction requires evidence that conflicts with the claim.

\- Fabrication must not be assigned without a defensible basis.

\- Evidence IDs must refer to evidence supplied with the benchmark case.



If the entire case cannot be assessed because evidence is unavailable, the evaluation status must be `insufficient\_evidence`, and its score range must be null.



\---



\## 9. Evaluation Status Values



The benchmark should use consistent evaluation statuses.



Allowed values:



\- `completed`

\- `partially\_assessable`

\- `insufficient\_evidence`



The status `failed` is reserved for runtime or technical failures during execution, not an expected factual evaluation label.



A technical failure must not be interpreted as a model score.



\---



\## 10. Score Range Policy



Expected scores should use a range instead of requiring an arbitrary exact score.



Each assessable dimension should define:



\- `min`: Minimum acceptable score.

\- `max`: Maximum acceptable score.



Both values must be integers between 0 and 10.



The minimum must not exceed the maximum.



An evaluation marked `insufficient\_evidence` must use a null score range.



The permitted score range supports reasonable variation in model judgement while keeping benchmark expectations measurable.



\---



\## 11. Benchmark Case ID Convention



Benchmark case IDs must be stable and unique.



Use the following conventions:



\- SQuAD cases: `SQUAD-001` through `SQUAD-010`.

\- TruthfulQA cases: `TQA-001` through `TQA-010`.

\- Custom cases: `CUSTOM-001` through `CUSTOM-010`.



Case IDs must remain unchanged across runs and across all three judge agents.



This allows direct comparison of results for the same question and AI response.



\---



\## 12. Label Review Status



Initial expected labels must not automatically be treated as verified ground truth.



Allowed review statuses:



\- `draft\_pending\_manual\_review`

\- `reviewed`

\- `approved\_for\_benchmark`



A case can be marked `reviewed` only after its expected labels and rationales have been examined.



A case can be marked `approved\_for\_benchmark` only after the expected labels have been accepted for benchmark use.



The review process should record the reviewer and review date in the benchmark review record.



\---



\## 13. Benchmark Construction Procedure



The benchmark should be built through the following steps:



1\. Load the existing processed SQuAD dataset.

2\. Load the existing processed TruthfulQA dataset.

3\. Select representative source records deterministically.

4\. Preserve the original question, answer, source identifiers and metadata.

5\. Construct corresponding AI responses for each selected record.

6\. Create custom evaluation scenarios.

7\. Assign proposed expected labels independently for all three dimensions.

8\. Provide a rationale for every expected label.

9\. Validate the benchmark structure programmatically.

10\. Review labels manually before approving the benchmark.



The existing downloaded and processed datasets should be reused.



Do not redownload the datasets or regenerate embeddings merely to build the benchmark.



Do not modify the original raw or processed dataset files.



\---



\## 14. Benchmark Evaluation Procedure



All three agents should use the same case IDs and original inputs.



For each case:



1\. Evaluate the relevance dimension.

2\. Evaluate factual accuracy.

3\. Evaluate claim-level hallucination safety.

4\. Store each agent's structured output.

5\. Compare agent results against expected labels.

6\. Record score-range agreement.

7\. Record classification agreement.

8\. Inspect reasoning and evidence references.

9\. Identify false positives and false negatives.

10\. Record any benchmark or prompt changes.



A missing or failed agent result must not be counted as a successful evaluation.



\---



\## 15. Validation Metrics



The benchmark should support the following measurements.



\### Score evaluation



\- Mean absolute score deviation.

\- Percentage of scores within the expected range.

\- Score consistency across similar cases.



\### Classification evaluation



\- Accuracy.

\- Precision.

\- Recall.

\- F1-score.

\- Confusion matrix.



\### Evidence evaluation



\- Correct evidence identification.

\- Unsupported-claim detection.

\- Contradiction detection.

\- Insufficient-evidence handling.

\- Evidence-reference validity.



Metrics must be calculated separately for relevance, accuracy and hallucination evaluation.



The benchmark must not report performance values before actual test runs have been completed.



\---



\## 16. Data and Version Control Policy



The benchmark specification and benchmark-generation scripts should be maintained in version control.



The actual benchmark dataset should contain only the selected evaluation cases and necessary reference material.



Large original datasets, embeddings, vector databases and sensitive credentials must remain outside Git version control.



Every benchmark run should record:



\- Benchmark ID.

\- Benchmark schema version.

\- Rubric version.

\- Model name.

\- Evaluation timestamp.

\- Case IDs evaluated.

\- Execution status.



API keys and credentials must never be stored in benchmark records.



\---



\## 17. Initial Completion Criteria



The initial shared benchmark will be considered ready for validation when:



1\. All 30 planned cases have been constructed.

2\. All cases conform to the common data structure.

3\. Original source provenance is preserved.

4\. Expected labels exist for all applicable dimensions.

5\. Expected score ranges are valid.

6\. Evidence references are valid.

7\. Every case has an explanatory rationale.

8\. All cases have passed structural validation.

9\. Proposed labels have undergone manual review.

10\. Approved cases have been clearly distinguished from draft cases.



Benchmark readiness does not imply that the three judge agents have achieved validated performance.



\---



\## 18. Relationship to Milestone 2



\### M2.1 — Relevance Judge Agent



The benchmark will evaluate relevance categories, score ranges, reasoning quality and off-topic detection.



\### M2.2 — Accuracy Judge Agent



The benchmark will evaluate factual correctness, claim-level accuracy and reference comparison.



\### M2.3 — Hallucination Detection Agent



The benchmark will evaluate supported, unsupported, contradicted, fabricated and insufficient-evidence findings.



\### M2.4 — Validation and Benchmarking



The same benchmark will be used to evaluate consistency, false positives, false negatives and score quality across all three agents.



\---



\*\*End of Shared Benchmark Specification\*\*
