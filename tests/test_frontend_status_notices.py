import sys
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
sys.path.insert(0, str(FRONTEND_DIR))

from status_utils import evaluation_notice


def scored_results():
    return {
        "relevance": {"score": 10},
        "accuracy": {"score": 9},
        "hallucination": {"score": 10},
        "completeness": {"score": 10},
    }


def test_all_four_numeric_scores_show_success():
    result = {
        "evaluation_status": "completed",
        "results": scored_results(),
        "agent_errors": {},
    }

    level, message = evaluation_notice(result)

    assert level == "success"
    assert "All 4 judges" in message


def test_insufficient_evidence_shows_warning_not_success():
    results = scored_results()
    results["hallucination"] = {
        "score": None,
        "evaluation_status": "insufficient_evidence",
    }

    level, message = evaluation_notice({
        "evaluation_status": "completed",
        "results": results,
        "agent_errors": {},
    })

    assert level == "warning"
    assert "Hallucination Safety" in message
    assert "Insufficient evidence" in message


def test_missing_judge_result_shows_warning():
    results = scored_results()
    del results["accuracy"]

    level, message = evaluation_notice({
        "evaluation_status": "partial",
        "results": results,
        "agent_errors": {},
    })

    assert level == "warning"
    assert "Accuracy" in message


def test_agent_error_names_failed_judge():
    level, message = evaluation_notice({
        "evaluation_status": "partial",
        "results": {"relevance": {"score": 8}},
        "agent_errors": {"hallucination": "test failure"},
    })

    assert level == "warning"
    assert "Hallucination Safety" in message


def test_failed_evaluation_without_scores_shows_error():
    level, message = evaluation_notice({
        "evaluation_status": "failed",
        "results": {},
        "agent_errors": {},
    })

    assert level == "error"
    assert "could not be completed" in message
