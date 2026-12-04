from typing import Any


JUDGE_LABELS = {
    "relevance": "Relevance",
    "accuracy": "Accuracy",
    "hallucination": "Hallucination Safety",
    "completeness": "Completeness",
}


def evaluation_notice(result: dict[str, Any]) -> tuple[str, str]:
    """Describe execution and score availability separately."""
    raw_outputs = result.get("results", {})
    outputs = raw_outputs if isinstance(raw_outputs, dict) else {}

    raw_errors = result.get("agent_errors", {})
    errors = raw_errors if isinstance(raw_errors, dict) else {}

    failed = [
        JUDGE_LABELS.get(key, str(key).replace("_", " ").title())
        for key in errors
    ]

    scored = []
    insufficient = []
    unavailable = []

    for key, label in JUDGE_LABELS.items():
        if key in errors:
            continue

        output = outputs.get(key)

        if not isinstance(output, dict):
            unavailable.append(label)
            continue

        if output.get("evaluation_status") == "insufficient_evidence":
            insufficient.append(label)
            continue

        score = output.get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            scored.append(label)
        else:
            unavailable.append(label)

    if result.get("evaluation_status") == "failed" and not scored:
        return "error", "Evaluation could not be completed. Check the judge errors."

    if failed:
        names = ", ".join(failed)
        return "warning", (
            "Evaluation execution finished with judge error(s): " + names + "."
        )

    if insufficient or unavailable:
        details = []

        if insufficient:
            details.append(
                "Insufficient evidence: " + ", ".join(insufficient) + "."
            )

        if unavailable:
            details.append(
                "No numerical score returned: " + ", ".join(unavailable) + "."
            )

        return "warning", (
            "The evaluation run finished, but not every judge produced "
            "a numerical score. " + " ".join(details)
        )

    if len(scored) == len(JUDGE_LABELS):
        return "success", f"All {len(scored)} judges returned numerical assessments."

    return "warning", "The evaluation finished, but judge results are incomplete."
