from backend.app.orchestrator import run_evaluation


def _outputs(accuracy=9, relevance=9, completeness=9, hallucination=9):
    return {
        "accuracy": {"score": accuracy, "evaluation_status": "completed", "issues": []},
        "relevance": {"score": relevance, "category": "fully_relevant", "reasoning": "Relevant", "strengths": [], "issues": []},
        "completeness": {
            "score": completeness,
            "evaluation_status": "completed",
            "issues": [],
            "missing_aspects": [],
            "partially_addressed_aspects": [],
        },
        "hallucination": {
            "score": hallucination,
            "evaluation_status": "completed",
            "issues": [],
            "claim_assessments": [],
            "hallucination_flags": [],
        },
    }


def _evaluators(values):
    return {name: (lambda _payload, value=value: value) for name, value in values.items()}


def test_four_judge_orchestration_returns_verdict_and_weighted_score():
    result = run_evaluation(
        {"question": "Explain photosynthesis", "ai_response": "Plants convert light into chemical energy."},
        evaluators=_evaluators(_outputs()),
    )
    assert result["evaluation_status"] == "completed"
    assert result["final_verdict"] == "Pass"
    assert result["overall_score"] == 9.0
    assert result["verdict"]["score_coverage"] == 1.0
    assert set(result["verdict"]["dimension_scores"]) == {
        "accuracy", "relevance", "completeness", "hallucination"
    }


def test_partial_four_judge_run_returns_needs_improvement_verdict():
    values = _outputs()
    values["completeness"] = RuntimeError("simulated completeness failure")

    def fail(_payload):
        raise RuntimeError("simulated completeness failure")

    evaluators = _evaluators(_outputs())
    evaluators["completeness"] = fail
    result = run_evaluation(
        {"question": "Explain photosynthesis", "ai_response": "Plants convert light into chemical energy."},
        evaluators=evaluators,
    )
    assert result["evaluation_status"] == "partial"
    assert result["final_verdict"] == "Needs Improvement"
    assert result["verdict"]["evaluation_status"] == "partial"


def test_legacy_three_judge_injected_map_does_not_create_m3_verdict():
    values = _outputs()
    legacy = {name: value for name, value in values.items() if name != "completeness"}
    result = run_evaluation(
        {"question": "Explain photosynthesis", "ai_response": "Plants convert light into chemical energy."},
        evaluators=_evaluators(legacy),
    )
    assert result["evaluation_status"] == "completed"
    assert result["overall_score"] is None
    assert result["final_verdict"] is None
    assert result.get("verdict") is None
