"""Deterministic weighted verdict aggregation for the four evaluation judges.

This module deliberately makes no model/API calls. It combines the structured
outputs produced by relevance, accuracy, hallucination, and completeness.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


RUBRIC_VERSION = "m3.2-v1"
DIMENSION_WEIGHTS: dict[str, float] = {
    "accuracy": 0.30,
    "relevance": 0.20,
    "completeness": 0.25,
    "hallucination": 0.25,
}
PASS_THRESHOLD = 8.0
NEEDS_IMPROVEMENT_THRESHOLD = 5.0
CRITICAL_HALLUCINATION_SCORE = 2


class VerdictCategory(str, Enum):
    PASS = "Pass"
    NEEDS_IMPROVEMENT = "Needs Improvement"
    FAIL = "Fail"


class DimensionVerdict(BaseModel):
    """Normalized display information for one judge dimension."""

    model_config = ConfigDict(extra="forbid")

    score: float | None = Field(default=None, ge=0.0, le=10.0)
    status: str = Field(min_length=1, max_length=100)
    weight: float = Field(ge=0.0, le=1.0)
    weighted_contribution: float | None = Field(default=None, ge=0.0, le=10.0)
    issues: list[str] = Field(default_factory=list, max_length=100)


class VerdictEvaluation(BaseModel):
    """Structured overall verdict returned by the deterministic verdict engine."""

    model_config = ConfigDict(extra="forbid")

    overall_score: float | None = Field(default=None, ge=0.0, le=10.0)
    final_verdict: VerdictCategory
    evaluation_status: str = Field(pattern="^(completed|partial|insufficient_data)$")
    score_coverage: float = Field(ge=0.0, le=1.0)
    dimension_scores: dict[str, DimensionVerdict]
    weights: dict[str, float]
    critical_issues: list[str] = Field(default_factory=list, max_length=100)
    major_issues: list[str] = Field(default_factory=list, max_length=200)
    reasoning_summary: str = Field(min_length=1, max_length=6000)
    rubric_version: str = RUBRIC_VERSION

    @field_validator("reasoning_summary", "rubric_version")
    @classmethod
    def non_blank_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned


def _to_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    if hasattr(value, "model_dump") and callable(value.model_dump):
        dumped = value.model_dump(mode="python")
        if isinstance(dumped, dict):
            return dumped
    if hasattr(value, "dict") and callable(value.dict):
        dumped = value.dict()
        if isinstance(dumped, dict):
            return dumped
    raise TypeError("Each judge result must be a dictionary or Pydantic model.")


def _clean_strings(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    for value in values:
        if isinstance(value, str) and value.strip():
            text = value.strip()
            if text not in cleaned:
                cleaned.append(text)
    return cleaned


def _read_score(dimension: str, result: dict[str, Any] | None) -> float | None:
    if result is None or "score" not in result or result.get("score") is None:
        return None
    raw = result["score"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"{dimension} score must be a number from 0 to 10 or null.")
    score = float(raw)
    if not math.isfinite(score) or not 0.0 <= score <= 10.0:
        raise ValueError(f"{dimension} score must be a finite number from 0 to 10.")
    return round(score, 2)


def _claim_findings(result: dict[str, Any]) -> list[tuple[str, str, list[str]]]:
    """Return claim ID, classification and finding types for hallucination claims."""
    found: list[tuple[str, str, list[str]]] = []
    claims = result.get("claim_assessments", [])
    if not isinstance(claims, list):
        return found
    for claim in claims:
        if not isinstance(claim, Mapping):
            continue
        claim_id = str(claim.get("claim_id", "unknown"))
        classification = str(claim.get("classification", "")).lower()
        finding_types = [
            str(item).lower()
            for item in (claim.get("finding_types", []) or [])
            if isinstance(item, str)
        ]
        found.append((claim_id, classification, finding_types))
    return found


def evaluate_verdict(
    results: Mapping[str, Any],
    agent_errors: Mapping[str, Any] | None = None,
) -> VerdictEvaluation:
    """Combine the four judge outputs using the M3.2 weighted scoring rubric.

    Available scores are re-normalized over their available weights. Missing or
    insufficient-evidence scores are never converted to zero. A verdict cannot
    be Pass when one or more weighted dimensions are unavailable. Explicit
    contradicted/fabricated hallucination findings and a hallucination safety
    score of 0-2 trigger a Fail override.
    """
    if not isinstance(results, Mapping):
        raise TypeError("results must be a mapping of dimension names to judge outputs.")
    errors = dict(agent_errors or {})

    normalized_results: dict[str, dict[str, Any] | None] = {}
    dimension_outputs: dict[str, DimensionVerdict] = {}
    scored_weight = 0.0
    weighted_total = 0.0
    major_issues: list[str] = []
    critical_issues: list[str] = []

    for dimension, weight in DIMENSION_WEIGHTS.items():
        raw_result = results.get(dimension)
        result = _to_mapping(raw_result) if raw_result is not None else None
        normalized_results[dimension] = result
        score = _read_score(dimension, result)
        status = str((result or {}).get("evaluation_status") or ("scored" if score is not None else "unavailable"))
        issues = _clean_strings((result or {}).get("issues"))

        if score is not None:
            scored_weight += weight
            weighted_total += score * weight
        else:
            error_text = errors.get(dimension)
            reason = (
                f"{dimension.title()} score unavailable ({status})."
                if not error_text
                else f"{dimension.title()} judge failed: {error_text}"
            )
            if reason not in major_issues:
                major_issues.append(reason)

        for issue in issues:
            message = f"{dimension.title()}: {issue}"
            if message not in major_issues:
                major_issues.append(message)

        dimension_outputs[dimension] = DimensionVerdict(
            score=score,
            status=status,
            weight=weight,
            weighted_contribution=None,
            issues=issues,
        )

    overall_score: float | None = None
    if scored_weight > 0:
        overall_score = round(weighted_total / scored_weight, 2)
        for dimension, dimension_output in dimension_outputs.items():
            if dimension_output.score is not None:
                contribution = dimension_output.score * DIMENSION_WEIGHTS[dimension] / scored_weight
                dimension_output.weighted_contribution = round(contribution, 2)

    score_coverage = round(scored_weight, 4)
    if scored_weight == 0:
        evaluation_status = "insufficient_data"
    elif scored_weight < 1.0:
        evaluation_status = "partial"
    else:
        evaluation_status = "completed"

    # Detailed completeness omissions should be visible in the final verdict.
    completeness = normalized_results.get("completeness") or {}
    missing_aspects = _clean_strings(completeness.get("missing_aspects"))
    partial_aspects = _clean_strings(completeness.get("partially_addressed_aspects"))
    if missing_aspects:
        major_issues.append("Completeness omissions: " + "; ".join(missing_aspects[:10]))
    if partial_aspects:
        major_issues.append("Partially addressed aspects: " + "; ".join(partial_aspects[:10]))

    # A score of 0-2 indicates the hallucination rubric's critical-risk range.
    hallucination = normalized_results.get("hallucination") or {}
    hallucination_score = dimension_outputs["hallucination"].score
    if hallucination_score is not None and hallucination_score <= CRITICAL_HALLUCINATION_SCORE:
        critical_issues.append(
            f"Hallucination safety score is {hallucination_score:g}/10, in the critical-risk range (0-2)."
        )

    for claim_id, classification, finding_types in _claim_findings(hallucination):
        if classification == "contradicted" or {"contradicted", "fabricated"}.intersection(finding_types):
            labels = sorted({classification} if classification == "contradicted" else set())
            labels.extend(sorted({"contradicted", "fabricated"}.intersection(finding_types)))
            label_text = ", ".join(dict.fromkeys(labels)) or "critical finding"
            message = f"Hallucination judge identified {label_text} claim {claim_id}."
            if message not in critical_issues:
                critical_issues.append(message)

    # Accuracy errors are highlighted, but only evidence-backed critical
    # hallucination findings trigger the unconditional Fail override.
    accuracy = normalized_results.get("accuracy") or {}
    incorrect_claims = []
    accuracy_claims = accuracy.get("claim_assessments", [])
    if isinstance(accuracy_claims, list):
        for claim in accuracy_claims:
            if isinstance(claim, Mapping) and str(claim.get("classification", "")).lower() == "incorrect":
                incorrect_claims.append(str(claim.get("claim_id", "unknown")))
    if incorrect_claims:
        major_issues.append(
            "Accuracy judge identified incorrect claims: " + ", ".join(incorrect_claims[:20])
        )

    if critical_issues:
        final_verdict = VerdictCategory.FAIL
        verdict_reason = "A critical hallucination or factual contradiction override was triggered."
    elif overall_score is None:
        final_verdict = VerdictCategory.NEEDS_IMPROVEMENT
        verdict_reason = "There are no assessable numeric dimension scores, so a reliable overall score cannot be calculated."
    elif overall_score < NEEDS_IMPROVEMENT_THRESHOLD:
        final_verdict = VerdictCategory.FAIL
        verdict_reason = f"The weighted score is below {NEEDS_IMPROVEMENT_THRESHOLD:.1f}/10."
    elif score_coverage < 1.0:
        final_verdict = VerdictCategory.NEEDS_IMPROVEMENT
        verdict_reason = "One or more evaluation dimensions are unavailable; a Pass verdict is withheld."
    elif overall_score >= PASS_THRESHOLD:
        final_verdict = VerdictCategory.PASS
        verdict_reason = f"The weighted score meets the Pass threshold of {PASS_THRESHOLD:.1f}/10."
    else:
        final_verdict = VerdictCategory.NEEDS_IMPROVEMENT
        verdict_reason = (
            f"The weighted score is at least {NEEDS_IMPROVEMENT_THRESHOLD:.1f}/10 but below "
            f"the Pass threshold of {PASS_THRESHOLD:.1f}/10."
        )

    score_text = "unavailable" if overall_score is None else f"{overall_score:.2f}/10"
    summary_parts = [
        f"Overall verdict: {final_verdict.value}.",
        f"Weighted score: {score_text}.",
        f"Score coverage: {score_coverage * 100:.0f}% of configured dimension weight.",
        verdict_reason,
    ]
    if critical_issues:
        summary_parts.append("Critical issues: " + " ".join(critical_issues))
    if major_issues:
        summary_parts.append("Major issues: " + " ".join(major_issues[:12]))
    if evaluation_status == "partial":
        summary_parts.append(
            "The displayed weighted score is normalized across available scores only; unavailable dimensions were not treated as zero."
        )

    return VerdictEvaluation(
        overall_score=overall_score,
        final_verdict=final_verdict,
        evaluation_status=evaluation_status,
        score_coverage=score_coverage,
        dimension_scores=dimension_outputs,
        weights=dict(DIMENSION_WEIGHTS),
        critical_issues=critical_issues,
        major_issues=major_issues,
        reasoning_summary=" ".join(summary_parts),
        rubric_version=RUBRIC_VERSION,
    )
