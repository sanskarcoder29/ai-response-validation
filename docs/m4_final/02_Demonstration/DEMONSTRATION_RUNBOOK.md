# Final Demonstration Runbook and Speaking Script

**Project:** Development of AI Response Validation System with Hallucination Detection Assistance
**Prepared:** 10 December 2026
**Target duration:** 8–10 minutes (can be shortened to 5–6 minutes)

## 1. Demonstration objective

Show the complete system workflow using two candidate response sources: a ChatGPT/GPT-6-labelled controlled response set and a set of responses captured from Google Gemini. Demonstrate single evaluation, saved result retrieval, CSV batch processing, dashboard analysis, PDF report export, claim-level evidence and limitations.

**Important terminology:** ChatGPT/GPT-6 and Gemini are the candidate response sources. The platform's four evaluator agents use the configured Gemini judge model by default; this is separate from the candidate response source. The test set is a controlled four-case challenge set, not a statistically representative model leaderboard.

## 2. Pre-demo checklist

- [ ] Laptop connected to power; Windows screen reader/NVDA configured as needed.
- [ ] Python virtual environment exists and dependencies are installed.
- [ ] Local `.env` contains a valid Gemini key; do not show the file or key.
- [ ] Reference vector database exists at `data/processed/reference_vectors.db` if demonstrating the no-source RAG path.
- [ ] Start FastAPI in CMD 1:

```cmd
cd /d "E:\SANSKAR_GIT_HUB_WORKSPACE\ai-response-validation"
.venv\Scripts\activate
python -m uvicorn backend.app.main:app --reload
```

- [ ] Start Streamlit in CMD 2:

```cmd
cd /d "E:\SANSKAR_GIT_HUB_WORKSPACE\ai-response-validation"
.venv\Scripts\activate
python -m streamlit run frontend\streamlit_app.py
```

- [ ] Open `http://localhost:8501` and confirm the backend-connected indicator.
- [ ] Confirm the two saved batch names and IDs:
  - ChatGPT/GPT-6-labelled: `7f89d19a-5ef7-4f97-8760-0f084f77acf0`
  - Gemini: `c62f5431-7bc9-45ae-9afc-75e7362be545`
- [ ] Keep the regenerated PDF reports and source CSV files available locally.
- [ ] Avoid live reruns during the presentation unless quota and time are confirmed; saved results are sufficient for the walkthrough.

## 3. Suggested slide sequence and narration

### Slide 1 — Title

“Good morning. I am presenting the AI Response Validation System with Hallucination Detection Assistance. The project evaluates AI-generated responses for relevance, factual accuracy, hallucination safety and completeness, and provides an evidence-based quality verdict.”

### Slide 2 — Problem and motivation

“An AI answer can sound fluent and still contain incorrect claims, unsupported statements or missing details. The goal is to make quality review more structured and explainable rather than relying only on a single overall impression.”

### Slide 3 — Architecture

“The user interacts through Streamlit. FastAPI validates the request and coordinates evaluation. The system prepares evidence from a supplied source document or, when no source is provided, from the local reference knowledge base. Four specialized judges return structured assessments. A deterministic Verdict Agent combines the available scores. Results are stored in SQLite and displayed in the dashboard or exported as a PDF.”

### Slide 4 — Four judge agents

“Relevance checks whether the answer addresses the question. Accuracy checks factual claims against the reference. Hallucination Safety checks whether claims are supported, contradicted or insufficiently evidenced. Completeness checks whether every requested aspect is addressed. The judges have separate responsibilities, so a response can be complete in coverage but still factually wrong.”

### Slide 5 — Verdict model

“The project-defined weights are Accuracy 30%, Relevance 20%, Completeness 25% and Hallucination Safety 25%. A Pass requires at least 8 out of 10 and full score coverage. Needs Improvement covers scores from 5 to below 8, and it is also used when dimensions are missing and a Pass must be withheld. Fail applies below 5 or when a critical contradiction condition is triggered. Missing scores are not treated as zero; the system reports coverage.”

### Slide 6 — Single evaluation walkthrough

“In the Evaluate Response screen, the user enters the original question and AI-generated response. Reference answer and source document are optional. When a source document is supplied, it is used directly as evidence. When it is absent, the application attempts RAG retrieval. After submission, the four judge outputs, reasoning, evidence, weighted score and verdict are displayed. The saved-result screen can retrieve an earlier evaluation by ID.”

### Slide 7 — Batch workflow

“The batch module accepts a UTF-8 CSV with required question and ai_response columns and optional reference_answer and source_document columns. It supports up to 100 non-empty rows and a 5 MB file. Rows are validated and then processed sequentially through the same evaluation endpoint. A row-level error is retained instead of silently removing that row.”

### Slide 8 — ChatGPT/GPT-6-labelled benchmark

“This first controlled response set contains four cases: complete, incomplete, factually incorrect and mostly correct with an unsupported numerical claim. Four records were processed; three completed and one was partial because the Hallucination Judge output failed schema validation. The batch average was 5.71 out of 10. The report preserves the missing dimension and the judge error rather than treating it as zero.”

### Slide 9 — Gemini benchmark

“The Gemini set was captured using matching challenge prompts and the same photosynthesis question, reference answer and source document. All four records completed. Its average was 6.24 out of 10. The unsupported numerical claim in Case 4 was identified by Accuracy as incorrect and by Hallucination Safety as unsupported.”

### Slide 10 — Comparison and interpretation

“The two batch averages were 5.71 and 6.24. Both had one Pass, two Needs Improvement and one Fail. These are small controlled challenge sets, not a definitive model ranking. The response wording differs between sources, and one ChatGPT row had partial judge coverage. The results demonstrate how the validation platform reports structured weaknesses across two response sources.”

### Slide 11 — Dashboard

“The dashboard reads saved structured results from SQLite. It shows verdict counts, dimension averages, score distributions, hallucination claim frequency, completeness gaps and common issues. Filters can isolate a source, verdict, status, batch and score range. The drill-down opens the underlying individual evaluation.”

### Slide 12 — PDF report

“The PDF report is generated from the saved batch records. It includes batch metadata, summary charts, dimension averages, verdict counts, claim-level assessments, completeness findings, source evidence, judge reasoning and deterministic improvement recommendations. We fixed a report issue where a finding could show ‘Claim text unavailable’; the exporter now resolves claim wording by claim ID and de-duplicates repeated findings.”

### Slide 13 — Testing and validation evidence

“The local full test suite reported 221 passing tests and one non-fatal deprecation warning. Focused PDF regression tests reported 18 passing tests. We also validated correct, incomplete, incorrect and unsupported examples, including a separate no-manual-source RAG case. The application retained partial results when an individual judge failed rather than stopping the entire record.”

### Slide 14 — Testing and validation evidence (visual summary)

“This slide summarizes the automated and live checks. The full local run passed 221 tests, the focused PDF regression group passed 18 tests, and no automated tests failed. Manual checks covered single evaluation, saved-result retrieval, two four-row batches, dashboard filters, saved-batch exports and regenerated PDF reports. The larger 1, 25, 50 and 100-row tests used mocked judges, so they do not establish live provider throughput.”

### Slide 15 — Limitations and next steps

“We also want to be transparent about the remaining limitations. One GPT-labelled batch row had a Hallucination Judge schema-validation error, and a separate live test encountered a temporary Gemini HTTP 503. The retrieval corpus is finite, provider/model provenance is not yet stored as a first-class field for every historical record, and the large-batch performance tests used mocks rather than live provider calls. The PDFs were visually inspected and use a linear text layout, but they have not received formal PDF/UA certification. Future work includes stronger structured-output validation, additional retrieval evaluation, model-provenance storage and formal accessibility review.”

### Slide 16 — Conclusion

“The project brings together evidence retrieval, four independent judges, weighted verdicts, stored history, dashboards and PDF reporting in one workflow. The two controlled benchmark batches demonstrate how the platform evaluates different response sources and identifies omissions, incorrect claims and unsupported statements. Thank you.”

## 4. Live app navigation checklist

1. **Evaluate Response:** show the question/response inputs and optional reference fields.
2. **Retrieve Saved Evaluation:** retrieve the known correct photosynthesis evaluation or the RAG watermelon-seed evaluation.
3. **Batch Evaluation:** show CSV upload, row validation, saved batch result and summary metrics. Prefer saved results over rerunning live batches.
4. **Batch Dashboard:** select the ChatGPT/GPT-6-labelled batch and state its metrics; then select Gemini and state its metrics. Set all other filters consistently.
5. **Individual record drill-down:** open the Gemini Case 4 record and point out the unsupported glucose-production claim, Accuracy classification, Hallucination flag and evidence ID.
6. **Saved batch report export:** select each saved batch and download/preview its PDF.

## 5. Key record identifiers

- ChatGPT/GPT-6-labelled batch: `7f89d19a-5ef7-4f97-8760-0f084f77acf0`.
- Gemini batch: `c62f5431-7bc9-45ae-9afc-75e7362be545`.
- Gemini unsupported-claim evaluation: `c7add589-18ae-4d71-8398-c7ce2e3f2449`.
- RAG watermelon-seed evaluation: `4b90d12c-2235-4cbb-bd49-1d6aca20c6e9`.

## 6. Screen-reader and recording notes

- Use browser page navigation and headings to move between major Streamlit sections.
- Read the four dimension score cards and the overall verdict explicitly; do not rely on charts alone.
- In dashboard filters, announce the selected source/batch so the comparison is clear.
- Expand the individual record details before narrating claim findings.
- PDF reports use a linear text order; when showing a PDF, use continuous reading order rather than attempting to interpret the chart visually.
- Do not show `.env`, API keys, terminal command history containing secrets, or private database records.
- For recording, use the existing local video capture setup and confirm microphone audio is present before the final take.

## 7. Evidence and delivery checklist

- [x] ChatGPT/GPT-6-labelled batch evaluated and saved.
- [x] Gemini response batch evaluated and saved.
- [x] Dashboard filters verified for both batches independently.
- [x] Saved batch export selectors verified for both batches.
- [x] ChatGPT PDF regenerated and checked (22 pages).
- [x] Gemini PDF regenerated and checked (24 pages).
- [x] PDF claim-text resolution/de-duplication fix installed and tested.
- [x] Full test suite result recorded: 221 passed, 1 warning.
- [ ] Final mentor-facing demonstration video recorded and link added to the delivery note.
- [ ] Mentor's specific submission naming/format instructions confirmed, if any.
