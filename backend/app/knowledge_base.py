
import math
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from backend.retrieval.retriever import retrieve_for_question

load_dotenv(Path(__file__).resolve().parents[2] / '.env')




def _minimum_similarity_score() -> float:
    """Read and validate the configurable evidence similarity threshold."""
    raw_value = os.getenv("KB_MIN_SIMILARITY_SCORE", "0.80").strip()

    try:
        threshold = float(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "KB_MIN_SIMILARITY_SCORE must be a number between -1 and 1."
        ) from exc

    if not math.isfinite(threshold) or not -1.0 <= threshold <= 1.0:
        raise ValueError(
            "KB_MIN_SIMILARITY_SCORE must be between -1 and 1."
        )

    return threshold

def search_reference(
    query: str,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    """
    Search the local SQLite reference vector database.

    Query embeddings are generated using Gemini.
    Reference vectors are searched locally using NumPy.

    The returned structure preserves compatibility with
    the existing FastAPI knowledge-base search endpoint.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query must not be empty.")

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or top_k < 1
    ):
        raise ValueError("top_k must be a positive integer.")

    minimum_score = _minimum_similarity_score()
    retrieved_results = retrieve_for_question(
        question=query,
        top_k=top_k,
    )

    matches: list[dict[str, Any]] = []

    for result in retrieved_results:
        try:
            similarity_score = float(result.get("similarity_score"))
        except (TypeError, ValueError):
            continue

        if (
            not math.isfinite(similarity_score)
            or not -1.0 <= similarity_score <= 1.0
            or similarity_score < minimum_score
        ):
            continue

        original_metadata = result.get("metadata") or {}

        if not isinstance(original_metadata, dict):
            original_metadata = {}

        metadata = dict(original_metadata)

        metadata.update(
            {
                "chunk_id": result.get("chunk_id"),
                "dataset": result.get("dataset"),
                "record_id": result.get("record_id"),
                "chunk_index": result.get("chunk_index"),
            }
        )

        match = {
            "text": result.get("text", ""),
            "metadata": metadata,
            "distance": 1.0 - similarity_score,
            "rank": int(result["rank"]),
            "similarity_score": similarity_score,
        }

        matches.append(match)

    return matches
