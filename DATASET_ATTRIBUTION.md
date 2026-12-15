# Reference-data attribution and licensing notes

The project's local RAG reference index contains records labelled `SQuAD` and
`TruthfulQA`. The current index was inspected locally and contains 1,343
SQuAD-labelled records and 892 TruthfulQA-labelled records (2,235 total).

## SQuAD

The Stanford Question Answering Dataset (SQuAD) is attributed to Pranav
Rajpurkar, Robin Jia, and Percy Liang. Stanford distributes SQuAD 2.0 under
Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0).

- Dataset and license notice: https://rajpurkar.github.io/SQuAD-explorer/
- Paper: https://arxiv.org/abs/1806.03822
- License text: https://creativecommons.org/licenses/by-sa/4.0/

## TruthfulQA

TruthfulQA is attributed to Stephanie Lin, Jacob Hilton, and Owain Evans.
The upstream project repository identifies its license as Apache License 2.0.

- Upstream project and license: https://github.com/sylinrl/TruthfulQA
- Paper: https://arxiv.org/abs/2109.07958

## Project-generated vector index

`data/processed/reference_vectors.db` is a project-generated SQLite retrieval
index containing source text/chunks, metadata, and Gemini Embedding 2 vectors.
The presence of generated embeddings does not remove the obligations that
apply to the underlying source text. Preserve the attribution and applicable
license notices when redistributing the index. The repository's software
`LICENSE` does not replace these dataset notices.

This file records provenance for the dataset labels found in the index; it is
not legal advice. Confirm the precise source versions and redistribution terms
for any additional material before publishing the database publicly.
