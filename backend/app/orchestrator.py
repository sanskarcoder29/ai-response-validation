from collections.abc import Mapping
from typing import Any, Callable

DIMENSIONS = ("relevance", "accuracy", "hallucination")


def _default_evaluators():
    from backend.agents.relevance_judge import evaluate_relevance
    from backend.agents.accuracy_judge import evaluate_accuracy
    from backend.agents.hallucination_judge import evaluate_hallucinations

    return {
        "relevance": evaluate_relevance,
        "accuracy": evaluate_accuracy,
        "hallucination": evaluate_hallucinations,
    }


def _to_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        result = value.model_dump(mode="json")
    elif hasattr(value, "dict") and callable(value.dict):
        result = value.dict()
    elif isinstance(value, dict):
        result = value
    else:
        raise TypeError("Judge must return a dictionary or Pydantic model.")

    if not isinstance(result, dict):
        raise TypeError("Judge returned a non-object evaluation.")

    return result


def _normalize_submission(submission: Any) -> dict[str, Any]:
    if hasattr(submission, "model_dump"):
        payload = submission.model_dump(mode="python")
    elif hasattr(submission, "dict") and callable(submission.dict):
        payload = submission.dict()
    elif isinstance(submission, Mapping):
        payload = dict(submission)
    else:
        raise TypeError(
            "Submission must be a dictionary or Pydantic model."
        )

    for field in ("question", "ai_response"):
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be non-empty text.")

    evidence = payload.get("supporting_evidence", [])
    if evidence is None:
        evidence = []

    if not isinstance(evidence, list):
        raise ValueError("supporting_evidence must be a list.")

    payload["supporting_evidence"] = evidence
    return payload


def run_evaluation(
    submission: Any,
    evaluators: dict[
        str, Callable[[dict[str, Any]], Any]
    ] | None = None,
) -> dict[str, Any]:
    from backend.benchmarking.benchmark_runner import make_agent_inputs

    payload = _normalize_submission(submission)
    active_evaluators = (
        evaluators if evaluators is not None else _default_evaluators()
    )

    missing = set(DIMENSIONS) - set(active_evaluators)
    if missing:
        raise ValueError(f"Missing judge evaluators: {sorted(missing)}")

    agent_inputs = make_agent_inputs({"input": payload})

    results = {}
    errors = {}

    for dimension in DIMENSIONS:
        try:
            raw = active_evaluators[dimension](agent_inputs[dimension])
            results[dimension] = _to_dict(raw)
        except Exception as exc:
            errors[dimension] = f"{type(exc).__name__}: {exc}"

    if len(results) == 3:
        status = "completed"
    elif results:
        status = "partial"
    else:
        status = "failed"

    return {
        "evaluation_status": status,
        "results": results,
        "agent_errors": errors,
        "overall_score": None,
        "final_verdict": None,
        "notice": (
            "Judge dimensions are evaluated independently. "
            "No overall score or final verdict is calculated."
        ),
    }
