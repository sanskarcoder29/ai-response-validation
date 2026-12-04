"""Milestone 2.4 benchmark validation and evaluation utilities.

Safe defaults:
- Loading/validating the benchmark makes no network calls.
- Exporting a manual-review ledger makes no network calls.
- Live judge calls require BOTH --run-live and --confirm-live-api.
- Metrics are calculated only for cases marked approved in the separate review ledger.
- The source benchmark JSON is never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BENCHMARK = PROJECT_ROOT / "benchmarks" / "m2_shared_benchmark.json"
DEFAULT_LEDGER = PROJECT_ROOT / "benchmarks" / "m2_manual_review_ledger.json"
DEFAULT_RUNS_DIR = PROJECT_ROOT / "benchmarks" / "runs"
DIMENSIONS = ("relevance", "accuracy", "hallucination")
VALID_REVIEW_STATES = {"pending", "approved", "needs_revision"}


class BenchmarkValidationError(ValueError):
    """Raised when benchmark or review-ledger structure is invalid."""


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BenchmarkValidationError(
            f"Invalid JSON in {path.name}: {exc.msg} at line {exc.lineno}, column {exc.colno}."
        ) from exc
    if not isinstance(data, dict):
        raise BenchmarkValidationError(f"{path.name} must contain a JSON object.")
    return data


def load_benchmark(path: str | Path = DEFAULT_BENCHMARK) -> dict[str, Any]:
    """Load and structurally validate the shared benchmark without changing it."""
    benchmark_path = Path(path)
    benchmark = _read_json(benchmark_path)
    validate_benchmark(benchmark)
    return benchmark


def validate_benchmark(benchmark: dict[str, Any]) -> dict[str, Any]:
    """Validate benchmark IDs, input fields, expected dimensions and evidence links."""
    if not isinstance(benchmark.get("benchmark_id"), str) or not benchmark["benchmark_id"].strip():
        raise BenchmarkValidationError("benchmark_id is required.")
    if not isinstance(benchmark.get("rubric_version"), str) or not benchmark["rubric_version"].strip():
        raise BenchmarkValidationError("rubric_version is required.")

    cases = benchmark.get("cases")
    if not isinstance(cases, list) or not cases:
        raise BenchmarkValidationError("cases must be a non-empty list.")

    seen_ids: set[str] = set()
    distribution: dict[str, int] = {}
    label_statuses: dict[str, int] = {}

    for index, case in enumerate(cases):
        location = f"cases[{index}]"
        if not isinstance(case, dict):
            raise BenchmarkValidationError(f"{location} must be an object.")
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise BenchmarkValidationError(f"{location}.case_id is required.")
        if case_id in seen_ids:
            raise BenchmarkValidationError(f"Duplicate case_id: {case_id}")
        seen_ids.add(case_id)

        source = case.get("source") or {}
        dataset = source.get("dataset") if isinstance(source, dict) else None
        if not isinstance(dataset, str) or not dataset.strip():
            raise BenchmarkValidationError(f"{case_id}: source.dataset is required.")
        distribution[dataset] = distribution.get(dataset, 0) + 1

        inputs = case.get("input")
        if not isinstance(inputs, dict):
            raise BenchmarkValidationError(f"{case_id}: input must be an object.")
        for required in ("question", "ai_response"):
            value = inputs.get(required)
            if not isinstance(value, str) or not value.strip():
                raise BenchmarkValidationError(f"{case_id}: input.{required} must be non-empty text.")

        evidence = inputs.get("supporting_evidence", [])
        if not isinstance(evidence, list):
            raise BenchmarkValidationError(f"{case_id}: supporting_evidence must be a list.")
        evidence_ids: set[str] = set()
        for evidence_index, item in enumerate(evidence):
            if not isinstance(item, dict):
                raise BenchmarkValidationError(f"{case_id}: evidence item {evidence_index} must be an object.")
            evidence_id = item.get("evidence_id")
            text = item.get("text")
            if not isinstance(evidence_id, str) or not evidence_id.strip():
                raise BenchmarkValidationError(f"{case_id}: evidence item {evidence_index} has no evidence_id.")
            if evidence_id in evidence_ids:
                raise BenchmarkValidationError(f"{case_id}: duplicate evidence_id {evidence_id}.")
            evidence_ids.add(evidence_id)
            if not isinstance(text, str) or not text.strip():
                raise BenchmarkValidationError(f"{case_id}: evidence {evidence_id} has empty text.")

        expected = case.get("expected")
        if not isinstance(expected, dict):
            raise BenchmarkValidationError(f"{case_id}: expected must be an object.")
        for dimension in DIMENSIONS:
            if not isinstance(expected.get(dimension), dict):
                raise BenchmarkValidationError(f"{case_id}: expected.{dimension} is required.")

        status = case.get("label_status", "unspecified")
        if not isinstance(status, str):
            raise BenchmarkValidationError(f"{case_id}: label_status must be text.")
        label_statuses[status] = label_statuses.get(status, 0) + 1

    summary = benchmark.get("summary", {})
    if isinstance(summary, dict) and summary.get("total_cases") not in (None, len(cases)):
        raise BenchmarkValidationError(
            f"summary.total_cases says {summary.get('total_cases')} but {len(cases)} cases were found."
        )

    return {
        "benchmark_id": benchmark["benchmark_id"],
        "rubric_version": benchmark["rubric_version"],
        "total_cases": len(cases),
        "dataset_distribution": distribution,
        "label_status_distribution": label_statuses,
        "all_labels_manually_approved": all(
            case.get("label_status") == "approved" for case in cases
        ),
    }


def build_review_ledger(benchmark: dict[str, Any]) -> dict[str, Any]:
    """Create a separate human-review ledger; original benchmark remains unchanged."""
    validate_benchmark(benchmark)
    entries = []
    for case in benchmark["cases"]:
        entries.append({
            "case_id": case["case_id"],
            "source": case["source"],
            "input": case["input"],
            "review_status": "pending",
            "reviewer": "",
            "reviewed_at_utc": None,
            "review_notes": "",
            # Preserve generated labels separately from human-approved labels.
            "draft_expected": case["expected"],
            "approved_expected": None,
        })
    return {
        "review_ledger_version": "1.0",
        "benchmark_id": benchmark["benchmark_id"],
        "rubric_version": benchmark["rubric_version"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "instructions": (
            "Review each case's question, response, reference answer and evidence. Edit expected labels/ranges "
            "as needed, then set review_status to approved. Do not approve a case without human review."
        ),
        "cases": entries,
    }


def write_review_ledger(
    benchmark_path: str | Path = DEFAULT_BENCHMARK,
    ledger_path: str | Path = DEFAULT_LEDGER,
    *,
    overwrite: bool = False,
) -> Path:
    """Write a new review ledger without ever changing the source benchmark."""
    benchmark = load_benchmark(benchmark_path)
    destination = Path(ledger_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not overwrite:
        raise FileExistsError(
            f"Review ledger already exists: {destination}. Use --overwrite-ledger only if you intend to replace it."
        )
    ledger = build_review_ledger(benchmark)
    destination.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def validate_review_ledger(benchmark: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    """Ensure the ledger matches the benchmark and only recognized review states are used."""
    if ledger.get("benchmark_id") != benchmark.get("benchmark_id"):
        raise BenchmarkValidationError("Review ledger benchmark_id does not match the benchmark.")
    if ledger.get("rubric_version") != benchmark.get("rubric_version"):
        raise BenchmarkValidationError("Review ledger rubric_version does not match the benchmark.")
    entries = ledger.get("cases")
    if not isinstance(entries, list):
        raise BenchmarkValidationError("Review ledger cases must be a list.")
    expected_ids = [case["case_id"] for case in benchmark["cases"]]
    observed_ids = [entry.get("case_id") for entry in entries if isinstance(entry, dict)]
    if len(observed_ids) != len(entries) or len(observed_ids) != len(set(observed_ids)):
        raise BenchmarkValidationError("Review ledger has invalid or duplicate case IDs.")
    if set(observed_ids) != set(expected_ids):
        raise BenchmarkValidationError("Review ledger case IDs do not exactly match the benchmark.")
    approved = 0
    for entry in entries:
        state = entry.get("review_status")
        if state not in VALID_REVIEW_STATES:
            raise BenchmarkValidationError(
                f"{entry['case_id']}: invalid review_status {state!r}."
            )
        if state == "approved":
            expected = entry.get("approved_expected")
            if not isinstance(expected, dict) or any(not isinstance(expected.get(d), dict) for d in DIMENSIONS):
                raise BenchmarkValidationError(
                    f"{entry['case_id']}: approved case needs approved_expected labels for all three dimensions."
                )
            approved += 1
    return {"total_cases": len(entries), "approved_cases": approved, "pending_cases": len(entries) - approved}


def _model_dump(result: Any) -> dict[str, Any]:
    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")
    if isinstance(result, dict):
        return result
    raise TypeError("Judge function must return a Pydantic model or dictionary.")


def _default_evaluators() -> dict[str, Callable[[dict[str, Any]], Any]]:
    # Lazy imports keep validation and review-ledger commands network-free.
    from backend.agents.relevance_judge import evaluate_relevance
    from backend.agents.accuracy_judge import evaluate_accuracy
    from backend.agents.hallucination_judge import evaluate_hallucinations
    return {
        "relevance": evaluate_relevance,
        "accuracy": evaluate_accuracy,
        "hallucination": evaluate_hallucinations,
    }


def make_agent_inputs(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Map one shared case to each judge's input contract.

    Hallucination evaluation receives source passages only. The benchmark's
    reference_answer is supplied to accuracy and completeness as an expected-coverage guide;
    hallucination evaluation still receives source passages only. This avoids
    treating a short answer string as independent source evidence
    when a custom case intentionally has no supporting passage.
    """
    item = case["input"]
    shared = {
        "question": item["question"],
        "ai_response": item["ai_response"],
    }
    evidence = item.get("supporting_evidence", [])
    return {
        "relevance": dict(shared),
        "accuracy": {
            **shared,
            "reference_answer": item.get("reference_answer"),
            "supporting_evidence": evidence,
        },
        "hallucination": {
            **shared,
            "supporting_evidence": evidence,
        },
        "completeness": {
            **shared,
            "reference_answer": item.get("reference_answer"),
            "supporting_evidence": evidence,
        },
    }


def run_benchmark_cases(
    benchmark: dict[str, Any],
    *,
    limit: int = 1,
    evaluators: dict[str, Callable[[dict[str, Any]], Any]] | None = None,
    comparison_eligible_case_ids: set[str] | None = None,
    checkpoint_path: Path | None = None,
    resume_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run judges with atomic per-judge checkpoints and safe resume support.

    HTTP 429/quota errors stop the run immediately. Existing successful judge
    outputs are reused when resume_data is supplied; only missing/failed judges
    are invoked again. Checkpoint writes are local filesystem operations only.
    """
    validate_benchmark(benchmark)
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer.")

    eligible_case_ids = (
        set(comparison_eligible_case_ids)
        if comparison_eligible_case_ids is not None
        else None
    )
    if eligible_case_ids is None:
        selected = benchmark["cases"][:limit]
    else:
        known_ids = {case["case_id"] for case in benchmark["cases"]}
        unknown_ids = eligible_case_ids - known_ids
        if unknown_ids:
            raise ValueError(f"Unknown approved case IDs: {sorted(unknown_ids)}")
        selected = [
            case for case in benchmark["cases"]
            if case["case_id"] in eligible_case_ids
        ][:limit]

    active_evaluators = evaluators or _default_evaluators()
    for dimension in DIMENSIONS:
        if dimension not in active_evaluators:
            raise ValueError(f"Missing evaluator for dimension: {dimension}")

    serialized_source = json.dumps(benchmark, sort_keys=True, ensure_ascii=False).encode("utf-8")
    benchmark_sha256 = hashlib.sha256(serialized_source).hexdigest()

    if resume_data is not None:
        if not isinstance(resume_data, dict):
            raise ValueError("Resume data must be a JSON object.")
        if resume_data.get("benchmark_id") != benchmark.get("benchmark_id"):
            raise ValueError("Resume file belongs to a different benchmark ID.")
        if resume_data.get("benchmark_sha256") != benchmark_sha256:
            raise ValueError("Resume file benchmark hash does not match the selected benchmark.")
        if resume_data.get("rubric_version") != benchmark.get("rubric_version"):
            raise ValueError("Resume file rubric version does not match the selected benchmark.")

    selected_ids = {case["case_id"] for case in selected}
    records_by_id: dict[str, dict[str, Any]] = {}
    if resume_data is not None:
        for saved_record in resume_data.get("records", []):
            if not isinstance(saved_record, dict):
                continue
            case_id = saved_record.get("case_id")
            if case_id in selected_ids:
                if case_id in records_by_id:
                    raise ValueError(f"Duplicate case ID in resume records: {case_id}")
                records_by_id[case_id] = dict(saved_record)

    run_id = datetime.now(timezone.utc).strftime("m2-%Y%m%dT%H%M%SZ")
    created_at_utc = datetime.now(timezone.utc).isoformat()
    quota_stopped = False
    interrupted_reason: str | None = None

    def is_quota_error(exc: Exception) -> bool:
        message = f"{type(exc).__name__}: {exc}".lower()
        markers = (
            "429", "quota", "rate limit", "rate_limit",
            "resource exhausted", "resource_exhausted", "too many requests",
        )
        return any(marker in message for marker in markers)

    def ordered_records() -> list[dict[str, Any]]:
        return [records_by_id[case["case_id"]] for case in selected if case["case_id"] in records_by_id]

    def make_run_payload(status: str) -> dict[str, Any]:
        current_records = ordered_records()
        fully_successful = sum(
            not (record.get("agent_errors") or {})
            and set((record.get("agent_outputs") or {}).keys()) == set(DIMENSIONS)
            for record in current_records
        )
        return {
            "run_id": run_id,
            "created_at_utc": created_at_utc,
            "benchmark_id": benchmark["benchmark_id"],
            "benchmark_sha256": benchmark_sha256,
            "rubric_version": benchmark["rubric_version"],
            "mode": (
                "approved_live_or_injected_evaluator_run"
                if eligible_case_ids is not None
                else "exploratory_live_or_injected_evaluator_run"
            ),
            "total_cases_requested": len(selected),
            "successful_case_count": fully_successful,
            "records": current_records,
            "run_status": status,
            "interrupted_reason": interrupted_reason,
            "checkpoint_path": str(checkpoint_path) if checkpoint_path is not None else None,
            "notice": (
                "Only manually approved ledger cases were selected. "
                "A record is comparison-eligible only when all three judges succeed."
                if eligible_case_ids is not None
                else "Draft benchmark labels are not ground truth. This run is exploratory until the corresponding "
                "review-ledger cases are manually approved. No overall system score is calculated."
            ),
        }

    def save_checkpoint(status: str) -> None:
        if checkpoint_path is None:
            return
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = checkpoint_path.with_name(checkpoint_path.name + ".tmp")
        temporary_path.write_text(
            json.dumps(make_run_payload(status), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(checkpoint_path)

    for case in selected:
        case_id = case["case_id"]
        previous = records_by_id.get(case_id, {})
        outputs = dict(previous.get("agent_outputs") or {})
        errors = dict(previous.get("agent_errors") or {})

        # A successful output is authoritative for resume purposes; do not call it again.
        for dimension in DIMENSIONS:
            if dimension in outputs:
                errors.pop(dimension, None)

        if set(outputs.keys()) == set(DIMENSIONS) and not errors:
            record = dict(previous)
            record.update({
                "case_id": case_id,
                "source_dataset": case["source"].get("dataset"),
                "label_status": (
                    "approved" if eligible_case_ids is not None and case_id in eligible_case_ids
                    else case.get("label_status", "unspecified")
                ),
                "comparison_eligible": bool(eligible_case_ids is not None and case_id in eligible_case_ids),
                "agent_outputs": outputs,
                "agent_errors": errors,
            })
            records_by_id[case_id] = record
            continue

        agent_inputs = make_agent_inputs(case)
        for index, dimension in enumerate(DIMENSIONS):
            if dimension in outputs:
                continue
            if quota_stopped:
                errors.setdefault(dimension, "Not run: stopped after Gemini quota/rate-limit error.")
                continue
            try:
                outputs[dimension] = _model_dump(active_evaluators[dimension](agent_inputs[dimension]))
                errors.pop(dimension, None)
            except Exception as exc:  # Preserve independent judge outcomes.
                errors[dimension] = f"{type(exc).__name__}: {exc}"
                if is_quota_error(exc):
                    quota_stopped = True
                    interrupted_reason = f"Quota/rate-limit error from {dimension}: {errors[dimension]}"

            # Record the partial case immediately after every judge attempt.
            if quota_stopped:
                for remaining_dimension in DIMENSIONS[index + 1:]:
                    if remaining_dimension not in outputs:
                        errors.setdefault(
                            remaining_dimension,
                            "Not run: stopped after Gemini quota/rate-limit error.",
                        )

            record = dict(previous)
            record.update({
                "case_id": case_id,
                "source_dataset": case["source"].get("dataset"),
                "label_status": (
                    "approved" if eligible_case_ids is not None and case_id in eligible_case_ids
                    else case.get("label_status", "unspecified")
                ),
                "comparison_eligible": bool(
                    eligible_case_ids is not None
                    and case_id in eligible_case_ids
                    and not errors
                    and set(outputs.keys()) == set(DIMENSIONS)
                ),
                "agent_outputs": outputs,
                "agent_errors": errors,
            })
            records_by_id[case_id] = record
            save_checkpoint("quota_interrupted" if quota_stopped else "in_progress")
            if quota_stopped:
                break

        if quota_stopped:
            break

        # Also checkpoint reused/fully populated records when no new call was needed.
        if case_id not in records_by_id or records_by_id[case_id].get("agent_outputs") != outputs:
            record = dict(previous)
            record.update({
                "case_id": case_id,
                "source_dataset": case["source"].get("dataset"),
                "label_status": (
                    "approved" if eligible_case_ids is not None and case_id in eligible_case_ids
                    else case.get("label_status", "unspecified")
                ),
                "comparison_eligible": bool(
                    eligible_case_ids is not None
                    and case_id in eligible_case_ids
                    and not errors
                    and set(outputs.keys()) == set(DIMENSIONS)
                ),
                "agent_outputs": outputs,
                "agent_errors": errors,
            })
            records_by_id[case_id] = record
            save_checkpoint("in_progress")

    records = ordered_records()
    all_cases_present = len(records) == len(selected)
    all_cases_successful = all_cases_present and all(
        not (record.get("agent_errors") or {})
        and set((record.get("agent_outputs") or {}).keys()) == set(DIMENSIONS)
        for record in records
    )
    run_status = "quota_interrupted" if quota_stopped else ("completed" if all_cases_successful else "incomplete")
    result = make_run_payload(run_status)
    save_checkpoint(run_status)
    return result



def _score_in_range(score: Any, score_range: Any) -> bool | None:
    if score is None or not isinstance(score, (int, float)) or not isinstance(score_range, dict):
        return None
    minimum, maximum = score_range.get("min"), score_range.get("max")
    if not isinstance(minimum, (int, float)) or not isinstance(maximum, (int, float)):
        return None
    return minimum <= score <= maximum


def compare_run_to_approved_ledger(
    run_data: dict[str, Any],
    benchmark: dict[str, Any],
    ledger: dict[str, Any],
) -> dict[str, Any]:
    """Compare agent outputs only with individually approved human labels."""
    ledger_summary = validate_review_ledger(benchmark, ledger)
    if ledger_summary["approved_cases"] == 0:
        raise BenchmarkValidationError(
            "No manually approved cases are available. Review cases in the separate ledger before calculating metrics."
        )
    if run_data.get("benchmark_id") != benchmark.get("benchmark_id"):
        raise BenchmarkValidationError("Run benchmark_id does not match the supplied benchmark.")
    if run_data.get("benchmark_sha256") != hashlib.sha256(
        json.dumps(benchmark, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest():
        raise BenchmarkValidationError("Run benchmark hash does not match the current benchmark file.")

    ledger_by_id = {item["case_id"]: item for item in ledger["cases"]}
    comparisons: dict[str, dict[str, Any]] = {d: {"cases_compared": 0, "score_in_expected_range": 0,
        "status_matches": 0, "status_comparisons": 0, "claim_matches": 0, "claim_comparisons": 0} for d in DIMENSIONS}

    hallucination_confusion = {"true_positive": 0, "false_positive": 0, "true_negative": 0, "false_negative": 0}
    unmatched = 0
    for record in run_data.get("records", []):
        approved_entry = ledger_by_id.get(record.get("case_id"))
        if not approved_entry or approved_entry.get("review_status") != "approved":
            unmatched += 1
            continue
        expected_all = approved_entry["approved_expected"]
        outputs = record.get("agent_outputs", {})
        for dimension in DIMENSIONS:
            actual = outputs.get(dimension)
            expected = expected_all.get(dimension, {})
            if not isinstance(actual, dict):
                continue
            bucket = comparisons[dimension]
            diagnostics = bucket.setdefault("claim_diagnostics", {
                "missing_expected_claims": [],
                "additional_actual_claims": [],
                "classification_mismatches": [],
                "finding_type_mismatches": [],
                "claim_text_mismatches": [],
            })
            bucket["cases_compared"] += 1
            within = _score_in_range(actual.get("score"), expected.get("score_range"))
            if within is not None and within:
                bucket["score_in_expected_range"] += 1
            expected_status = expected.get("evaluation_status")
            actual_status = actual.get("evaluation_status", "completed")
            if expected_status is not None:
                bucket["status_comparisons"] += 1
                if expected_status == actual_status:
                    bucket["status_matches"] += 1
            expected_claims = expected.get("expected_claims", [])
            actual_claims = actual.get("claim_assessments", [])
            expected_by_id = {c.get("claim_id"): c for c in expected_claims if isinstance(c, dict) and c.get("claim_id")}
            actual_by_id = {c.get("claim_id"): c for c in actual_claims if isinstance(c, dict) and c.get("claim_id")}
            missing_claim_ids = sorted(expected_by_id.keys() - actual_by_id.keys())
            additional_claim_ids = sorted(actual_by_id.keys() - expected_by_id.keys())
            for missing_id in missing_claim_ids:
                expected_claim = expected_by_id[missing_id]
                diagnostics["missing_expected_claims"].append({
                    "case_id": record.get("case_id"),
                    "claim_id": missing_id,
                    "expected_label": expected_claim.get("expected_label"),
                })
                if dimension == "hallucination":
                    missing_findings = set(expected_claim.get("finding_types", []))
                    missing_label = expected_claim.get("expected_label")
                    missing_is_positive = (
                        missing_label in {"contradicted", "unsupported", "fabricated"}
                        or bool(missing_findings.intersection({"unsupported", "fabricated", "contradicted"}))
                    )
                    if missing_is_positive:
                        hallucination_confusion["false_negative"] += 1
            for additional_id in additional_claim_ids:
                actual_claim = actual_by_id[additional_id]
                diagnostics["additional_actual_claims"].append({
                    "case_id": record.get("case_id"),
                    "claim_id": additional_id,
                    "actual_classification": actual_claim.get("classification"),
                    "actual_finding_types": sorted(set(actual_claim.get("finding_types", []))),
                    "claim_text": actual_claim.get("claim_text"),
                })
            for claim_id in expected_by_id.keys() & actual_by_id.keys():
                bucket["claim_comparisons"] += 1
                expected_label = expected_by_id[claim_id].get("expected_label")
                actual_label = actual_by_id[claim_id].get("classification")
                if expected_label != actual_label:
                    diagnostics["classification_mismatches"].append({
                        "case_id": record.get("case_id"),
                        "claim_id": claim_id,
                        "expected": expected_label,
                        "actual": actual_label,
                    })
                expected_text = " ".join(str(expected_by_id[claim_id].get("claim_text") or "").casefold().split())
                actual_text = " ".join(str(actual_by_id[claim_id].get("claim_text") or "").casefold().split())
                if expected_text and actual_text and expected_text != actual_text:
                    diagnostics["claim_text_mismatches"].append({
                        "case_id": record.get("case_id"),
                        "claim_id": claim_id,
                        "expected_text": expected_by_id[claim_id].get("claim_text"),
                        "actual_text": actual_by_id[claim_id].get("claim_text"),
                        "review_required": True,
                    })
                if expected_label == actual_label:
                    bucket["claim_matches"] += 1
                if dimension == "hallucination":
                    expected_findings = set(expected_by_id[claim_id].get("finding_types", []))
                    actual_findings = set(actual_by_id[claim_id].get("finding_types", []))
                    if expected_findings != actual_findings:
                        diagnostics["finding_type_mismatches"].append({
                            "case_id": record.get("case_id"),
                            "claim_id": claim_id,
                            "expected": sorted(expected_findings),
                            "actual": sorted(actual_findings),
                        })
                    # An insufficient-evidence classification can still carry an
                    # explicit unsupported finding. Keep that separate from a claim
                    # that is wholly unassessable and has no finding type.
                    if (expected_label == "insufficient_evidence" and not expected_findings) or (
                        actual_label == "insufficient_evidence" and not actual_findings
                    ):
                        continue
                    expected_positive = expected_label in {"contradicted", "unsupported", "fabricated"} or bool(
                        expected_findings.intersection({"unsupported", "fabricated", "contradicted"})
                    )
                    actual_positive = actual_label == "contradicted" or bool(
                        actual_findings.intersection({"unsupported", "fabricated", "contradicted"})
                    )
                    if expected_positive and actual_positive:
                        hallucination_confusion["true_positive"] += 1
                    elif not expected_positive and actual_positive:
                        hallucination_confusion["false_positive"] += 1
                    elif not expected_positive and not actual_positive:
                        hallucination_confusion["true_negative"] += 1
                    else:
                        hallucination_confusion["false_negative"] += 1

    return {
        "benchmark_id": benchmark["benchmark_id"],
        "rubric_version": benchmark["rubric_version"],
        "approved_cases_in_ledger": ledger_summary["approved_cases"],
        "run_records_without_approved_labels": unmatched,
        "dimension_comparisons": comparisons,
        "hallucination_claim_confusion_matrix": hallucination_confusion,
        "limitations": [
            "Only approved ledger cases are included in comparisons.",
            "Score-range agreement is not a calibrated accuracy metric.",
            "Hallucination false-positive/false-negative counts use claim IDs shared by expected and actual outputs.",
            "Missing expected positive hallucination claims count as false negatives and are reported separately.",
            "Additional actual claims are reported separately; they are not automatically false positives because annotations are not assumed exhaustive.",
            "Claim-text differences are diagnostics for human review, not automatic classification errors.",
            "No overall score or final verdict is calculated.",
        ],
    }


def _write_json_exclusive(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Milestone 2.4 benchmark validation and runner")
    parser.add_argument("--benchmark", default=str(DEFAULT_BENCHMARK), help="Path to the shared benchmark JSON")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER), help="Path to the separate manual-review ledger")
    parser.add_argument("--validate-only", action="store_true", help="Validate the benchmark; makes no API calls")
    parser.add_argument("--export-review-ledger", action="store_true", help="Create a separate pending manual-review ledger")
    parser.add_argument("--overwrite-ledger", action="store_true", help="Replace an existing review ledger (destructive)")
    parser.add_argument("--run-live", action="store_true", help="Call all three Gemini-backed judge agents")
    parser.add_argument("--confirm-live-api", action="store_true", help="Required confirmation for live Gemini API calls")
    parser.add_argument("--limit", type=int, default=1, help="Maximum number of cases to run (default: 1)")
    parser.add_argument("--output", default="", help="Optional explicit output JSON path for live run")
    parser.add_argument("--compare", default="", help="Compare a saved run JSON against approved labels in the review ledger")
    parser.add_argument("--checkpoint", default="", help="Atomically save progress after each judge attempt")
    parser.add_argument("--resume-from", default="", help="Resume successful judge outputs from a prior run JSON")
    args = parser.parse_args(argv)

    try:
        benchmark = load_benchmark(args.benchmark)
        summary = validate_benchmark(benchmark)
        print("BENCHMARK VALIDATION PASSED")
        print(json.dumps(summary, indent=2))

        if args.export_review_ledger:
            path = write_review_ledger(args.benchmark, args.ledger, overwrite=args.overwrite_ledger)
            print(f"Manual-review ledger created: {path}")

        if args.compare:
            ledger = _read_json(Path(args.ledger))
            run_data = _read_json(Path(args.compare))
            metrics = compare_run_to_approved_ledger(run_data, benchmark, ledger)
            report_path = DEFAULT_RUNS_DIR / f"comparison-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
            _write_json_exclusive(report_path, metrics)
            print(f"Comparison report saved: {report_path}")
            print(json.dumps(metrics, indent=2))

        if args.run_live:
            if not args.confirm_live_api:
                raise BenchmarkValidationError(
                    "Live API calls were not started. Add --confirm-live-api only when you are ready to use Gemini quota."
                )
            if args.limit < 1:
                raise BenchmarkValidationError("--limit must be at least 1.")
            ledger = _read_json(Path(args.ledger))
            ledger_summary = validate_review_ledger(benchmark, ledger)

            approved_case_ids = {
                entry["case_id"]
                for entry in ledger["cases"]
                if entry.get("review_status") == "approved"
                and isinstance(entry.get("approved_expected"), dict)
            }

            if not approved_case_ids:
                raise BenchmarkValidationError(
                    "No manually approved cases are available for live evaluation."
                )

            if len(approved_case_ids) != ledger_summary["approved_cases"]:
                raise BenchmarkValidationError(
                    "Approved ledger case count is inconsistent."
                )

            print(
                f"Approved cases available: {len(approved_case_ids)}"
            )
            print(
                f"Running up to {args.limit} approved cases."
            )

            if args.resume_from and not args.run_live:
                raise BenchmarkValidationError('--resume-from requires --run-live.')
            if args.run_live and not args.checkpoint:
                raise BenchmarkValidationError('--run-live requires --checkpoint for safe progress saving.')
            if args.resume_from and not args.checkpoint:
                raise BenchmarkValidationError('--resume-from requires --checkpoint.')
            checkpoint_path = Path(args.checkpoint) if args.checkpoint else None
            if checkpoint_path is not None and checkpoint_path.exists() and not args.resume_from:
                raise BenchmarkValidationError(f'Checkpoint already exists: {checkpoint_path}. Use --resume-from to continue it or choose a new path.')
            resume_data = json.loads(Path(args.resume_from).read_text(encoding='utf-8')) if args.resume_from else None
            result = run_benchmark_cases(
                benchmark,
                limit=args.limit,
                comparison_eligible_case_ids=approved_case_ids,
                checkpoint_path=checkpoint_path,
                resume_data=resume_data,
            )
            output_path = Path(args.output) if args.output else DEFAULT_RUNS_DIR / f"{result['run_id']}.json"
            _write_json_exclusive(output_path, result)
            print(f"Live benchmark run saved: {output_path}")
            print(f"Successful cases: {result['successful_case_count']}/{result['total_cases_requested']}")
            print(result["notice"])
        elif args.confirm_live_api:
            raise BenchmarkValidationError("--confirm-live-api requires --run-live.")

        if not args.validate_only and not args.export_review_ledger and not args.run_live and not args.compare:
            print("No action selected. Use --validate-only, --export-review-ledger, --run-live, or --compare.")
        return 0
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
