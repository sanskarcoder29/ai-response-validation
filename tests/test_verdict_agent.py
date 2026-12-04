import pytest

from backend.agents.verdict_agent import (
    DIMENSION_WEIGHTS,
    VerdictCategory,
    evaluate_verdict,
)


def result(score, **extra):
    payload = {"score": score, "evaluation_status": "completed", "issues": []}
    payload.update(extra)
    return payload


def all_results(accuracy=9, relevance=9, completeness=9, hallucination=9, **overrides):
    values = {
        "accuracy": accuracy if isinstance(accuracy, dict) else result(accuracy),
        "relevance": relevance if isinstance(relevance, dict) else result(relevance),
        "completeness": completeness if isinstance(completeness, dict) else result(
            completeness, missing_aspects=[], partially_addressed_aspects=[]
        ),
        "hallucination": hallucination if isinstance(hallucination, dict) else result(
            hallucination, claim_assessments=[], hallucination_flags=[]
        ),
    }
    values.update(overrides)
    return values


def test_weights_sum_to_one():
    assert sum(DIMENSION_WEIGHTS.values()) == pytest.approx(1.0)


def test_high_scores_produce_pass():
    verdict = evaluate_verdict(all_results(accuracy=9, relevance=8, completeness=8, hallucination=9))
    assert verdict.final_verdict == VerdictCategory.PASS
    assert verdict.overall_score == 8.55
    assert verdict.evaluation_status == "completed"
    assert verdict.score_coverage == 1.0


def test_mid_range_score_produces_needs_improvement():
    verdict = evaluate_verdict(all_results(accuracy=6, relevance=7, completeness=6, hallucination=8))
    assert verdict.final_verdict == VerdictCategory.NEEDS_IMPROVEMENT
    assert verdict.overall_score == 6.7


def test_low_score_produces_fail():
    verdict = evaluate_verdict(all_results(accuracy=3, relevance=5, completeness=4, hallucination=5))
    assert verdict.final_verdict == VerdictCategory.FAIL
    assert verdict.overall_score == 4.15


def test_contradicted_hallucination_claim_forces_fail_even_with_high_average():
    data = all_results(accuracy=10, relevance=10, completeness=10, hallucination=10)
    data["hallucination"]["claim_assessments"] = [{
        "claim_id": "C1",
        "classification": "contradicted",
        "finding_types": ["contradicted"],
    }]
    verdict = evaluate_verdict(data)
    assert verdict.overall_score == 10.0
    assert verdict.final_verdict == VerdictCategory.FAIL
    assert verdict.critical_issues


def test_fabricated_finding_forces_fail():
    data = all_results(
        hallucination=result(
            8,
            claim_assessments=[{
                "claim_id": "C2",
                "classification": "contradicted",
                "finding_types": ["fabricated"],
            }],
        )
    )
    verdict = evaluate_verdict(data)
    assert verdict.final_verdict == VerdictCategory.FAIL


def test_critical_hallucination_score_forces_fail():
    verdict = evaluate_verdict(all_results(hallucination=2))
    assert verdict.final_verdict == VerdictCategory.FAIL
    assert any("critical-risk" in item for item in verdict.critical_issues)


def test_missing_scores_are_not_converted_to_zero_and_withhold_pass():
    data = all_results(
        accuracy=result(None, evaluation_status="insufficient_evidence"),
        relevance=8,
        completeness=8,
        hallucination=result(None, evaluation_status="insufficient_evidence"),
    )
    verdict = evaluate_verdict(data)
    assert verdict.overall_score == 8.0
    assert verdict.score_coverage == pytest.approx(0.45)
    assert verdict.evaluation_status == "partial"
    assert verdict.final_verdict == VerdictCategory.NEEDS_IMPROVEMENT
    assert verdict.dimension_scores["accuracy"].score is None


def test_no_numeric_scores_returns_no_overall_score():
    data = {
        name: result(None, evaluation_status="insufficient_evidence")
        for name in DIMENSION_WEIGHTS
    }
    verdict = evaluate_verdict(data)
    assert verdict.overall_score is None
    assert verdict.score_coverage == 0.0
    assert verdict.evaluation_status == "insufficient_data"
    assert verdict.final_verdict == VerdictCategory.NEEDS_IMPROVEMENT


def test_agent_errors_are_explained():
    data = all_results()
    data.pop("completeness")
    verdict = evaluate_verdict(data, {"completeness": "RuntimeError: test failure"})
    assert verdict.final_verdict == VerdictCategory.NEEDS_IMPROVEMENT
    assert any("Completeness judge failed" in item for item in verdict.major_issues)


def test_completeness_omissions_are_included_in_major_issues():
    data = all_results(
        completeness=result(
            6,
            missing_aspects=["Explain the second part"],
            partially_addressed_aspects=["Give a worked example"],
        )
    )
    verdict = evaluate_verdict(data)
    assert any("Explain the second part" in item for item in verdict.major_issues)
    assert any("Give a worked example" in item for item in verdict.major_issues)


@pytest.mark.parametrize("bad_score", [True, -1, 10.1, float("nan"), "8"])
def test_invalid_scores_are_rejected(bad_score):
    with pytest.raises(ValueError):
        evaluate_verdict(all_results(relevance=bad_score))


def test_summary_contains_score_coverage_and_threshold_context():
    verdict = evaluate_verdict(all_results(accuracy=7, relevance=7, completeness=7, hallucination=7))
    assert "Weighted score: 7.00/10" in verdict.reasoning_summary
    assert "Score coverage: 100%" in verdict.reasoning_summary
    assert "Pass threshold" in verdict.reasoning_summary
