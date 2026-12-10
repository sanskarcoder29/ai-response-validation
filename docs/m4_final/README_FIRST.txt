M4 FINAL SUBMISSION PACK — UPDATED VERSION
Project: Development of AI Response Validation System with Hallucination Detection Assistance
Prepared by: Sanskar Wanjari | Batch 5 Intern
Package date: 10 December 2026

CONTENTS

01_Documentation/
  Final Project Report (DOCX + Markdown)
  Technical Documentation (DOCX + Markdown)
  Requirement Traceability (DOCX + Markdown)
  Architecture, scoring rubric, datasets, test/evidence register and known limitations.

02_Demonstration/
  Final demonstration slides (16 slides)
  Demonstration runbook and speaking notes (DOCX + Markdown).

04_Source_Code/
  AI_Response_Validation_Source.zip — cleaned, portable source snapshot with forward-slash paths.
  Excludes populated .env files, local SQLite databases, virtual environments, caches, backup files and one-time patch/debug scripts.

evidence/
  Regenerated ChatGPT/GPT-6-labelled batch PDF (22 pages) and Gemini batch PDF (24 pages).
  Both report PDFs were content- and visually inspected after the V2 claim-text mapping fix.
  Benchmark CSVs, Gemini capture prompts/responses and test run summary.

VERIFIED RESULTS

- Full local Windows test run: 221 passed, 1 non-fatal warning, 4.15 seconds.
- Focused PDF regression group after the final PDF fix: 18 passed, 0.89 seconds.
- ChatGPT/GPT-6-labelled controlled response batch: 4 records; 3 completed, 1 partial; overall average 5.71/10.
- Gemini-captured controlled response batch: 4 records; all 4 completed; overall average 6.24/10.
- Both dashboard batches and both PDF exports were separately verified.

IMPORTANT SCOPE NOTES

- The GPT-6-labelled set is a controlled benchmark fixture; the Gemini set consists of responses captured in Gemini. These four-case sets are not a statistically representative model leaderboard.
- Candidate responses in both batches used the same supplied source document. A separate no-manual-reference/no-source evaluation demonstrated the RAG branch.
- One GPT-labelled record has an unavailable Hallucination Judge score due to schema validation; the report retains it as partial.
- The final mentor-facing M4.4 demonstration video/recording is still an operator task. The slides and runbook are prepared; add the final recording after it is captured.
- No formal WCAG or PDF/UA certification is claimed.

SUBMISSION GUIDANCE

Use the final report, technical documentation, slides/runbook, source ZIP and two batch PDFs as the core submission artifacts. Keep the earlier M4_Final_Submission_Pack.zip as an archive/backup; this updated pack supersedes it. Do not share populated .env files, API keys or personal local database files.
