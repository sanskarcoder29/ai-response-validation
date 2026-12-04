from collections.abc import Mapping
from typing import Any, Callable

LEGACY_DIMENSIONS = ("relevance", "accuracy", "hallucination")
DIMENSIONS = (*LEGACY_DIMENSIONS, "completeness")


def _default_evaluators():
    from backend.agents.relevance_judge import evaluate_relevance
    from backend.agents.accuracy_judge import evaluate_accuracy
    from backend.agents.hallucination_judge import evaluate_hallucinations
    from backend.agents.completeness_judge import evaluate_completeness

    return {
        "relevance": evaluate_relevance,
        "accuracy": evaluate_accuracy,
        "hallucination": evaluate_hallucinations,
        "completeness": evaluate_completeness,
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

    # Preserve legacy three-judge injected evaluator maps used by M2 tests.
    # The production default and any four-judge map run all M3 dimensions.
    required_dimensions = (
        DIMENSIONS if evaluators is None or "completeness" in active_evaluators
        else LEGACY_DIMENSIONS
    )
    missing = set(required_dimensions) - set(active_evaluators)
    if missing:
        raise ValueError(f"Missing judge evaluators: {sorted(missing)}")

    agent_inputs = make_agent_inputs({"input": payload})

    results = {}
    errors = {}

    for dimension in required_dimensions:
        try:
            raw = active_evaluators[dimension](agent_inputs[dimension])
            results[dimension] = _to_dict(raw)
        except Exception as exc:
            errors[dimension] = f"{type(exc).__name__}: {exc}"

    if len(results) == len(required_dimensions):
        status = "completed"
    elif results:
        status = "partial"
    else:
        status = "failed"

    # M3.2: calculate a deterministic weighted verdict only for the four-judge
    # M3 flow. Legacy three-judge injected evaluator maps remain unchanged.
    verdict_result = None
    if required_dimensions == DIMENSIONS and results:
        from backend.agents.verdict_agent import evaluate_verdict

        verdict_result = evaluate_verdict(results=results, agent_errors=errors)

    return {
        "evaluation_status": status,
        "results": results,
        "agent_errors": errors,
        "overall_score": (
            verdict_result.overall_score if verdict_result is not None else None
        ),
        "final_verdict": (
            verdict_result.final_verdict.value if verdict_result is not None else None
        ),
        "verdict": (
            verdict_result.model_dump(mode="json") if verdict_result is not None else None
        ),
        "notice": (
            verdict_result.reasoning_summary
            if verdict_result is not None
            else "Judge dimensions are evaluated independently. "
                 "No overall score or final verdict is calculated."
        ),
    }
