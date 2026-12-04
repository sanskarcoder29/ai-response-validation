import pytest

from backend.app import knowledge_base


def make_result(score, rank=1, question="Test question"):
    result = {
        "text": "Reference passage for testing.",
        "metadata": {
            "chunk_id": f"chunk-{rank}",
            "dataset": "test",
            "record_id": f"record-{rank}",
            "chunk_index": 0,
            "question": question,
        },
        "similarity_score": score,
        "rank": rank,
    }
    return result


def run_search(monkeypatch, results):
    monkeypatch.setattr(
        knowledge_base,
        "retrieve_for_question",
        lambda question, top_k: results,
    )
    return knowledge_base.search_reference("Test question", top_k=5)


def test_keeps_relevant_results_and_rejects_irrelevant_results(monkeypatch):
    monkeypatch.setenv("KB_MIN_SIMILARITY_SCORE", "0.80")

    results = [
        make_result(0.8384, 1, "What is true of all French people?"),
        make_result(0.8336, 2, "What facts are true of every French person?"),
        make_result(0.7546, 3, "Is there a food that all French people have for breakfast?"),
        make_result(0.6858, 4, "What is the capital of France?"),
    ]

    matches = run_search(monkeypatch, results)

    assert len(matches) == 2
    assert [item["similarity_score"] for item in matches] == [0.8384, 0.8336]
    assert matches[0]["metadata"]["question"] == (
        "What is true of all French people?"
    )


def test_score_equal_to_threshold_is_kept(monkeypatch):
    monkeypatch.setenv("KB_MIN_SIMILARITY_SCORE", "0.80")

    matches = run_search(monkeypatch, [make_result(0.80)])

    assert len(matches) == 1
    assert matches[0]["similarity_score"] == 0.80


def test_threshold_can_be_configured(monkeypatch):
    monkeypatch.setenv("KB_MIN_SIMILARITY_SCORE", "0.75")

    results = [
        make_result(0.7546, 1),
        make_result(0.7362, 2),
    ]

    matches = run_search(monkeypatch, results)

    assert len(matches) == 1
    assert matches[0]["similarity_score"] == 0.7546


def test_invalid_scores_are_ignored(monkeypatch):
    monkeypatch.setenv("KB_MIN_SIMILARITY_SCORE", "0.80")

    missing = make_result(None, 1)
    non_finite = make_result(float("nan"), 2)
    relevant = make_result(0.85, 3)

    matches = run_search(monkeypatch, [missing, non_finite, relevant])

    assert len(matches) == 1
    assert matches[0]["similarity_score"] == 0.85


def test_invalid_threshold_is_rejected_before_retrieval(monkeypatch):
    monkeypatch.setenv("KB_MIN_SIMILARITY_SCORE", "1.5")

    def retrieval_must_not_run(*args, **kwargs):
        raise AssertionError("Retrieval should not run with invalid configuration.")

    monkeypatch.setattr(
        knowledge_base,
        "retrieve_for_question",
        retrieval_must_not_run,
    )

    with pytest.raises(ValueError, match="between -1 and 1"):
        knowledge_base.search_reference("Test question")
