import pytest

from backend.app.orchestrator import run_evaluation


def sample_submission():
    return {
        "question": "What do plants use to make sugars?",
        "ai_response": "Plants use light energy.",
        "reference_answer": "Plants use light energy.",
        "supporting_evidence": [
            {
                "evidence_id": "E1",
                "text": "Plants use light energy to make sugars.",
            }
        ],
    }


def sample_evaluators():
    return {
        "relevance": lambda p: {
            "score": 9,
            "category": "fully_relevant",
        },
        "accuracy": lambda p: {
            "score": 9,
            "evaluation_status": "completed",
            "claim_assessments": [],
        },
        "hallucination": lambda p: {
            "score": 9,
            "evaluation_status": "completed",
            "claim_assessments": [],
            "hallucination_flags": [],
        },
    }


def test_all_three_judges_execute():
    result = run_evaluation(sample_submission(), sample_evaluators())

    assert result["evaluation_status"] == "completed"
    assert set(result["results"]) == {
        "relevance", "accuracy", "hallucination"
    }
    assert result["agent_errors"] == {}
    assert result["overall_score"] is None
    assert result["final_verdict"] is None


def test_hallucination_does_not_receive_reference_answer():
    received = {}

    def capture(name):
        def evaluator(payload):
            received[name] = payload
            return {"score": 9}
        return evaluator

    evaluators = {
        "relevance": capture("relevance"),
        "accuracy": capture("accuracy"),
        "hallucination": capture("hallucination"),
    }

    run_evaluation(sample_submission(), evaluators)

    assert "reference_answer" not in received["relevance"]
    assert "reference_answer" in received["accuracy"]
    assert "reference_answer" not in received["hallucination"]
    assert received["hallucination"]["supporting_evidence"][0][
        "evidence_id"
    ] == "E1"


def test_partial_failure_preserves_successful_judges():
    evaluators = sample_evaluators()

    def failing_accuracy(payload):
        raise RuntimeError("Simulated API failure")

    evaluators["accuracy"] = failing_accuracy
    result = run_evaluation(sample_submission(), evaluators)

    assert result["evaluation_status"] == "partial"
    assert "relevance" in result["results"]
    assert "hallucination" in result["results"]
    assert "accuracy" not in result["results"]
    assert "accuracy" in result["agent_errors"]


def test_all_failures_are_reported():
    def fail(payload):
        raise RuntimeError("Simulated failure")

    evaluators = {
        "relevance": fail,
        "accuracy": fail,
        "hallucination": fail,
    }

    result = run_evaluation(sample_submission(), evaluators)

    assert result["evaluation_status"] == "failed"
    assert result["results"] == {}
    assert len(result["agent_errors"]) == 3


def test_invalid_submission_is_rejected():
    with pytest.raises(ValueError, match="question"):
        run_evaluation(
            {"question": "", "ai_response": "Some response"},
            sample_evaluators(),
        )


def test_missing_evaluator_is_rejected():
    with pytest.raises(ValueError, match="Missing judge"):
        run_evaluation(
            sample_submission(),
            {"relevance": lambda p: {"score": 9}},
        )
