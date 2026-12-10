# Known Limitations, Risks and Follow-up Work

## 1. Judge/model reliability

- Live judge requests can fail due to HTTP 503/429, temporary provider demand or quota limits. The orchestrator preserves other completed dimensions and marks a result partial/failed as appropriate.
- One ChatGPT/GPT-6-labelled batch row triggered a Hallucination Judge Pydantic validation error: the output included a `fabricated` finding but did not satisfy the schema rule that fabricated findings require evidence-backed contradicted classification. That row remained partial; Accuracy independently identified the claim as incorrect.
- Rubric versions are distributed across agent modules: Relevance/Accuracy/Hallucination `m2.1-v1`, Completeness `m3.1-v1`, Verdict `m3.2-v1`. Model outputs can vary between runs.
- Accuracy and Completeness reasoning can overlap on omissions. Calibration and explicit separation of factual correctness from coverage should be reviewed.

## 2. Benchmark comparison validity

- The ChatGPT/GPT-6-labelled set and Gemini set are four-row controlled challenge datasets, not random samples or a formal benchmark with statistical power.
- The response wording and detail are not identical between the two sets. One ChatGPT row has missing Hallucination Safety coverage; all Gemini rows completed.
- The 0.53 point difference in overall averages is descriptive for these batches only. It is not evidence that one foundation model is generally better.
- The application does not persist a dedicated response-provider/model identifier; provider/source names are represented by batch filenames and the separate run register.

## 3. Retrieval and evidence

- Reference corpus includes 817 TruthfulQA records and a 500-record SQuAD pilot. It is not a comprehensive knowledge base.
- SQuAD has repeated source contexts that produce duplicate chunks/embeddings. Returned search results are deduplicated, but the source chunk and embedding files still contain repeats.
- Similarity scores are used for ranking/thresholding and are not calibrated confidence probabilities.
- When a user supplies a `source_document`, this is used directly and the RAG search branch is bypassed. The two provider batches used supplied source text; the RAG branch was demonstrated separately using an input with no supplied reference/source.
- Query-time embedding requires the Gemini API; a valid local vector index alone does not remove this external dependency.

## 4. Scale and operations

- CSV batches run sequentially with a maximum of 100 non-empty rows and a 5 MB file limit.
- Synthetic 1/25/50/100-row batch tests use mocked judges; no claim of live 100-row Gemini throughput is made.
- The system is validated as a local prototype. Authentication, authorization, concurrent multi-user workloads, operational monitoring, secret rotation, backup/retention policies and production deployment were not verified.

## 5. Reports and accessibility

- PDF reports are text-first with a linear reading order and were visually inspected for clipping/overlap. No formal PDF/UA certification or PAC accessibility validation is claimed.
- NVDA-assisted operation and manual output checking were used. This is not a formal WCAG audit.
- Pagination may split a long finding across adjacent pages; the text remains present and readable.

## 6. Prioritized follow-up

1. Tighten the Hallucination Judge schema/prompt contract and add more fabricated/unsupported output regression tests.
2. Add provider/model/source provenance to every submission, evaluation and batch record.
3. Calibrate scoring boundaries between Accuracy, Relevance and Completeness.
4. Deduplicate SQuAD contexts before chunking/embedding while preserving linked questions and answer metadata.
5. Build a labelled retrieval test set and measure retrieval quality.
6. Measure live batch latency/error rates under a quota-controlled load plan.
7. Conduct formal PDF/UA and WCAG accessibility review.
8. Add production authentication, concurrency controls, monitoring, retention and deployment hardening.
