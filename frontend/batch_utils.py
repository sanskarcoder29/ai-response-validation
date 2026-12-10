from __future__ import annotations

import csv
from collections import Counter
import io
import math
from typing import Any

REQUIRED_COLUMNS = ("question", "ai_response")
FIELD_LIMITS = {
    "question": 5000,
    "ai_response": 20000,
    "reference_answer": 10000,
    "source_document": 50000,
}
MAX_BATCH_ROWS = 100
MAX_CSV_BYTES = 5 * 1024 * 1024
FLAGGED_CLASSIFICATIONS = {"contradicted", "fabricated", "unsupported"}


def parse_batch_csv(content: bytes | str) -> dict[str, Any]:
    # CSV headers are case-insensitive; unknown extra columns are ignored.
    if isinstance(content, bytes):
        if len(content) > MAX_CSV_BYTES:
            return {"error": "CSV file exceeds the 5 MB upload limit.", "rows": []}
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return {
                "error": "CSV must use UTF-8 encoding. Re-save it as CSV UTF-8.",
                "rows": [],
            }
    elif isinstance(content, str):
        text = content.lstrip("\ufeff")
        if len(text.encode("utf-8")) > MAX_CSV_BYTES:
            return {"error": "CSV file exceeds the 5 MB upload limit.", "rows": []}
    else:
        return {"error": "CSV content must be bytes or text.", "rows": []}

    if not text.strip():
        return {"error": "The uploaded CSV file is empty.", "rows": []}

    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        headers = reader.fieldnames
        if not headers:
            return {"error": "The CSV file has no header row.", "rows": []}

        normalized = [
            item.strip().lower() if isinstance(item, str) else ""
            for item in headers
        ]
        if any(not item for item in normalized):
            return {"error": "The CSV contains an empty column name.", "rows": []}
        if len(set(normalized)) != len(normalized):
            return {"error": "The CSV contains duplicate column names.", "rows": []}

        missing = [name for name in REQUIRED_COLUMNS if name not in normalized]
        if missing:
            return {
                "error": "Missing required CSV column(s): " + ", ".join(missing),
                "rows": [],
            }

        rows: list[dict[str, Any]] = []
        for row_number, raw in enumerate(reader, start=2):
            if raw is None:
                continue
            if all(value is None or not str(value).strip() for value in raw.values()):
                continue

            error = (
                "This row contains more values than the header defines."
                if raw.get(None)
                else None
            )
            values: dict[str, str] = {}
            for original, normalized_name in zip(headers, normalized):
                value = raw.get(original)
                values[normalized_name] = value.strip() if isinstance(value, str) else ""

            payload = {
                "question": values.get("question", ""),
                "ai_response": values.get("ai_response", ""),
                "reference_answer": values.get("reference_answer") or None,
                "source_document": values.get("source_document") or None,
            }

            if error is None:
                for name in REQUIRED_COLUMNS:
                    if not payload[name]:
                        error = f"Required field '{name}' is blank."
                        break
                if error is None and len(payload["question"]) < 3:
                    error = "Field 'question' must contain at least 3 characters."
                if error is None:
                    for name, maximum in FIELD_LIMITS.items():
                        value = payload.get(name)
                        if value is not None and len(value) > maximum:
                            error = f"Field '{name}' exceeds the {maximum}-character limit."
                            break

            rows.append({
                "row_number": row_number,
                "payload": payload,
                "error": error,
                "status": "invalid" if error else "pending",
            })
            if len(rows) > MAX_BATCH_ROWS:
                return {
                    "error": (
                        f"The CSV contains more than {MAX_BATCH_ROWS} non-empty data rows. "
                        f"Split it into files of {MAX_BATCH_ROWS} rows or fewer."
                    ),
                    "rows": [],
                }
    except csv.Error as exc:
        return {"error": f"Could not parse CSV: {exc}", "rows": []}

    if not rows:
        return {"error": "The CSV contains no non-empty data rows.", "rows": []}

    return {
        "error": None,
        "rows": rows,
        "total_rows": len(rows),
        "valid_rows": sum(row["error"] is None for row in rows),
        "invalid_rows": sum(row["error"] is not None for row in rows),
    }


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _claim_counts(value: Any) -> tuple[int, int]:
    """Count unique assessable claims and unique flagged claims.

    A hallucination result normally contains both ``claim_assessments`` and
    ``hallucination_flags``. A flag points back to its assessment by
    ``claim_id``; it is not a second claim. Older or partial outputs may only
    contain a flag, so standalone flags are still counted once.

    Claims classified only as ``insufficient_evidence`` are not included in
    the assessable denominator unless they also carry an explicit finding
    type such as ``unsupported``.
    """
    claims: dict[str, bool] = {}
    anonymous_counter = 0
    visited: set[int] = set()

    def visit(item: Any) -> None:
        nonlocal anonymous_counter
        if isinstance(item, dict):
            object_id = id(item)
            if object_id in visited:
                return
            visited.add(object_id)

            classification = str(
                item.get("classification", "")
            ).strip().lower()
            finding_type = str(
                item.get("finding_type", "")
            ).strip().lower()
            finding_types = item.get("finding_types", [])
            if not isinstance(finding_types, (list, tuple, set)):
                finding_types = []
            normalized_finding_types = {
                str(value).strip().lower()
                for value in finding_types
                if isinstance(value, str) and value.strip()
            }

            is_flagged = (
                classification in FLAGGED_CLASSIFICATIONS
                or finding_type in FLAGGED_CLASSIFICATIONS
                or bool(normalized_finding_types.intersection(FLAGGED_CLASSIFICATIONS))
            )
            is_assessable = classification in {
                "supported",
                "contradicted",
                "unsupported",
                "fabricated",
            }

            # A standalone finding flag is also assessable even when it does
            # not repeat the full claim classification.
            if is_assessable or is_flagged:
                claim_id = item.get("claim_id")
                if isinstance(claim_id, str) and claim_id.strip():
                    key = "id:" + claim_id.strip()
                else:
                    claim_text = (
                        item.get("claim_text")
                        or item.get("claim")
                        or item.get("text")
                    )
                    if isinstance(claim_text, str) and claim_text.strip():
                        normalized_text = " ".join(claim_text.lower().split())
                        key = "text:" + normalized_text
                    else:
                        anonymous_counter += 1
                        key = f"anonymous:{anonymous_counter}"

                claims[key] = claims.get(key, False) or is_flagged

            for child in item.values():
                visit(child)

        elif isinstance(item, (list, tuple)):
            for child in item:
                visit(child)

    visit(value)
    total = len(claims)
    flagged = sum(1 for is_flagged in claims.values() if is_flagged)
    return total, flagged


def aggregate_batch_results(records: list[dict[str, Any]]) -> dict[str, Any]:
    score_values: dict[str, list[float]] = {
        "relevance": [],
        "accuracy": [],
        "hallucination": [],
        "completeness": [],
        "overall_score": [],
    }
    verdict_counts: dict[str, int] = {}
    completed = partial = failed = invalid = 0
    claim_total = flagged_total = 0

    for record in records:
        if record.get("status") == "invalid":
            invalid += 1
            continue

        evaluation = record.get("evaluation")
        if not isinstance(evaluation, dict):
            failed += 1
            continue

        status = str(evaluation.get("evaluation_status", "failed")).lower()
        if status == "completed":
            completed += 1
        elif status == "partial":
            partial += 1
        else:
            failed += 1

        verdict = evaluation.get("final_verdict")
        if verdict is not None:
            label = str(verdict)
            verdict_counts[label] = verdict_counts.get(label, 0) + 1

        if _is_number(evaluation.get("overall_score")):
            score_values["overall_score"].append(float(evaluation["overall_score"]))

        results = evaluation.get("results")
        if isinstance(results, dict):
            for dimension in ("relevance", "accuracy", "hallucination", "completeness"):
                output = results.get(dimension)
                if isinstance(output, dict) and _is_number(output.get("score")):
                    score_values[dimension].append(float(output["score"]))
            hallucination = results.get("hallucination")
            if isinstance(hallucination, dict):
                count, flagged = _claim_counts(hallucination)
                claim_total += count
                flagged_total += flagged

    averages = {
        name: (sum(values) / len(values) if values else None)
        for name, values in score_values.items()
    }
    return {
        "total_records": len(records),
        "completed_records": completed,
        "partial_records": partial,
        "failed_records": failed,
        "invalid_records": invalid,
        "verdict_counts": verdict_counts,
        "average_scores": averages,
        "assessable_hallucination_claims": claim_total,
        "flagged_hallucination_claims": flagged_total,
        "hallucination_frequency": flagged_total / claim_total if claim_total else None,
    }


def batch_results_table(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Build one readable row for every valid, failed, or invalid CSV record.
    table_rows: list[dict[str, Any]] = []
    for record in records:
        evaluation = record.get("evaluation")
        evaluation = evaluation if isinstance(evaluation, dict) else {}
        payload = record.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        results = evaluation.get("results")
        results = results if isinstance(results, dict) else {}

        def score_for(dimension: str) -> Any:
            item = results.get(dimension)
            return item.get("score") if isinstance(item, dict) else None

        response_id = (
            evaluation.get("submission_id")
            or evaluation.get("evaluation_id")
            or "Unavailable"
        )
        table_rows.append({
            "CSV row": record.get("row_number", "Unknown"),
            "Question": payload.get("question", ""),
            "Response ID": response_id,
            "Relevance": score_for("relevance"),
            "Accuracy": score_for("accuracy"),
            "Hallucination safety": score_for("hallucination"),
            "Completeness": score_for("completeness"),
            "Overall score": evaluation.get("overall_score"),
            "Verdict": evaluation.get("final_verdict", "Unavailable"),
            "Status": record.get("status", "failed"),
        })
    return table_rows


def batch_results_csv(records: list[dict[str, Any]]) -> str:
    output = io.StringIO(newline="")
    fields = [
        "row_number", "question", "response_id", "status",
        "submission_id", "evaluation_id", "evaluation_status",
        "relevance_score", "accuracy_score",
        "hallucination_score", "completeness_score", "overall_score",
        "final_verdict", "error",
    ]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()

    for record in records:
        evaluation = record.get("evaluation")
        evaluation = evaluation if isinstance(evaluation, dict) else {}
        results = evaluation.get("results")
        results = results if isinstance(results, dict) else {}
        payload = record.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        row = {
            "row_number": record.get("row_number"),
            "question": payload.get("question", ""),
            "response_id": (
                evaluation.get("submission_id")
                or evaluation.get("evaluation_id")
            ),
            "status": record.get("status", "failed"),
            "submission_id": evaluation.get("submission_id"),
            "evaluation_id": evaluation.get("evaluation_id"),
            "evaluation_status": evaluation.get("evaluation_status"),
            "overall_score": evaluation.get("overall_score"),
            "final_verdict": evaluation.get("final_verdict"),
            "error": record.get("error"),
        }
        for dimension in ("relevance", "accuracy", "hallucination", "completeness"):
            output_item = results.get(dimension)
            row[f"{dimension}_score"] = (
                output_item.get("score") if isinstance(output_item, dict) else None
            )
        writer.writerow(row)

    return output.getvalue()



DASHBOARD_DIMENSIONS = {
    "relevance": "Relevance",
    "accuracy": "Accuracy",
    "hallucination": "Hallucination safety",
    "completeness": "Completeness",
}


def _evaluation_from_record(record: dict[str, Any]) -> dict[str, Any]:
    value = record.get("evaluation")
    return value if isinstance(value, dict) else {}


def _dimension_output(evaluation: dict[str, Any], dimension: str) -> dict[str, Any]:
    results = evaluation.get("results")
    if not isinstance(results, dict):
        return {}
    value = results.get(dimension)
    return value if isinstance(value, dict) else {}


def _overall_score(evaluation: dict[str, Any]) -> float | None:
    value = evaluation.get("overall_score")
    if value is None and isinstance(evaluation.get("verdict"), dict):
        value = evaluation["verdict"].get("overall_score")
    return float(value) if _is_number(value) else None


def filter_dashboard_records(
    records: list[dict[str, Any]],
    *,
    verdict: str = "All",
    min_score: float = 0.0,
    max_score: float = 10.0,
    source_type: str = "All",
    batch_id: str = "All",
    evaluation_status: str = "All",
) -> list[dict[str, Any]]:
    """Filter unified dashboard records without changing their source data.

    A non-default score range excludes records whose overall score is
    unavailable, because they cannot be compared to a numeric range.
    """
    low = max(0.0, min(float(min_score), 10.0))
    high = max(0.0, min(float(max_score), 10.0))
    if low > high:
        low, high = high, low

    selected = []
    for record in records:
        evaluation = _evaluation_from_record(record)
        record_verdict = evaluation.get("final_verdict")
        if record_verdict is None and isinstance(evaluation.get("verdict"), dict):
            record_verdict = evaluation["verdict"].get("final_verdict")
        record_verdict = str(record_verdict or "Unavailable").strip().lower()

        if verdict != "All" and record_verdict != str(verdict).strip().lower():
            continue

        record_source = str(record.get("source_type", "batch" if record.get("batch_id") else "single")).lower()
        if source_type != "All" and record_source != str(source_type).lower():
            continue

        if batch_id != "All" and str(record.get("batch_id") or "") != str(batch_id):
            continue

        record_status = str(
            evaluation.get("evaluation_status") or record.get("status") or "unknown"
        ).lower()
        if evaluation_status != "All" and record_status != str(evaluation_status).lower():
            continue

        score_filter_active = low > 0.0 or high < 10.0
        score = _overall_score(evaluation)
        if score_filter_active and score is None:
            continue
        if score is not None and not (low <= score <= high):
            continue

        selected.append(record)
    return selected


def dashboard_dimension_distribution(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return score-band counts for each judge dimension.

    Bands are left-inclusive/right-exclusive except the final band, which
    includes 10.0. Missing scores are excluded rather than counted as zero.
    """
    bands = [
        ("0–2", 0.0, 2.0),
        ("2–4", 2.0, 4.0),
        ("4–6", 4.0, 6.0),
        ("6–8", 6.0, 8.0),
        ("8–10", 8.0, 10.0),
    ]
    rows: list[dict[str, Any]] = []
    for key, label in DASHBOARD_DIMENSIONS.items():
        counts = {band[0]: 0 for band in bands}
        for record in records:
            evaluation = _evaluation_from_record(record)
            score = _dimension_output(evaluation, key).get("score")
            if not _is_number(score):
                continue
            numeric_score = float(score)
            if not 0.0 <= numeric_score <= 10.0:
                continue
            for index, (band_label, lower, upper) in enumerate(bands):
                if lower <= numeric_score < upper or (
                    index == len(bands) - 1 and numeric_score == upper
                ):
                    counts[band_label] += 1
                    break
        for band_label, _, _ in bands:
            rows.append({
                "Dimension": label,
                "Score range": band_label,
                "Responses": counts[band_label],
            })
    return rows


def _string_items(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if isinstance(item, str) and item.strip()]
    return []


def dashboard_completeness_summary(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize missing and partially addressed requirements from judge data."""
    responses_with_gaps = 0
    missing_count = 0
    partial_count = 0
    aspect_counts: Counter[str] = Counter()

    for record in records:
        evaluation = _evaluation_from_record(record)
        output = _dimension_output(evaluation, "completeness")
        missing = _string_items(output.get("missing_aspects"))
        missing.extend(_string_items(output.get("omissions")))
        partial = _string_items(output.get("partially_addressed_aspects"))

        assessments = output.get("requirement_assessments")
        if isinstance(assessments, list):
            for assessment in assessments:
                if not isinstance(assessment, dict):
                    continue
                status = str(assessment.get("status", "")).lower()
                requirement = str(
                    assessment.get("requirement")
                    or assessment.get("aspect")
                    or assessment.get("requirement_text")
                    or "Unspecified requirement"
                ).strip()
                if status in {"missing", "not_addressed", "unaddressed"}:
                    missing.append(requirement)
                elif status in {"partially_addressed", "partial"}:
                    partial.append(requirement)

        # Deduplicate repeated wording within this response because judges
        # may surface the same gap through both omissions and missing_aspects.
        unique_missing = {item.casefold(): item for item in missing}
        unique_partial = {item.casefold(): item for item in partial}
        missing = list(unique_missing.values())
        partial = [
            item for key, item in unique_partial.items()
            if key not in unique_missing
        ]

        if missing or partial:
            responses_with_gaps += 1
        missing_count += len(missing)
        partial_count += len(partial)
        for item in missing:
            aspect_counts[item] += 1
        for item in partial:
            aspect_counts[f"Partially addressed: {item}"] += 1

    return {
        "responses_with_gaps": responses_with_gaps,
        "missing_aspect_count": missing_count,
        "partially_addressed_count": partial_count,
        "top_gaps": [
            {"Aspect": aspect, "Occurrences": count}
            for aspect, count in aspect_counts.most_common(10)
        ],
    }


def dashboard_issue_summary(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Count recurring evaluation weaknesses from structured judge outputs."""
    low_accuracy = 0
    low_relevance = 0
    low_completeness = 0
    responses_with_flagged_claims = 0
    flagged_claim_count = 0
    common_issues: Counter[str] = Counter()

    for record in records:
        evaluation = _evaluation_from_record(record)
        accuracy = _dimension_output(evaluation, "accuracy")
        relevance = _dimension_output(evaluation, "relevance")
        completeness = _dimension_output(evaluation, "completeness")
        hallucination = _dimension_output(evaluation, "hallucination")

        accuracy_score = accuracy.get("score")
        relevance_score = relevance.get("score")
        completeness_score = completeness.get("score")

        if _is_number(accuracy_score) and float(accuracy_score) < 5.0:
            low_accuracy += 1
        if _is_number(relevance_score) and float(relevance_score) < 5.0:
            low_relevance += 1

        completeness_gaps = dashboard_completeness_summary([record])
        has_gaps = (
            completeness_gaps["missing_aspect_count"] > 0
            or completeness_gaps["partially_addressed_count"] > 0
        )
        if has_gaps or (
            _is_number(completeness_score) and float(completeness_score) < 8.0
        ):
            low_completeness += 1

        claim_count, flagged = _claim_counts(hallucination)
        flagged_claim_count += flagged
        if flagged:
            responses_with_flagged_claims += 1

        issue_texts: list[str] = []
        for key in ("critical_issues", "major_issues"):
            issue_texts.extend(_string_items(evaluation.get(key)))

        results = evaluation.get("results")
        if isinstance(results, dict):
            for output in results.values():
                if isinstance(output, dict):
                    issue_texts.extend(_string_items(output.get("issues")))
                    issue_texts.extend(_string_items(output.get("missing_aspects")))
                    issue_texts.extend(_string_items(output.get("omissions")))

        for issue in {item.casefold(): item for item in issue_texts}.values():
            common_issues[issue] += 1

    return {
        "low_accuracy_responses": low_accuracy,
        "low_relevance_responses": low_relevance,
        "incomplete_responses": low_completeness,
        "responses_with_flagged_claims": responses_with_flagged_claims,
        "flagged_claims": flagged_claim_count,
        "common_issues": [
            {"Issue": issue, "Responses": count}
            for issue, count in common_issues.most_common(10)
        ],
    }


def dashboard_records_table(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create a compact drill-down table for combined dashboard records."""
    rows = []
    for record in records:
        evaluation = _evaluation_from_record(record)
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        results = evaluation.get("results") if isinstance(evaluation.get("results"), dict) else {}

        def score_for(dimension: str) -> Any:
            output = results.get(dimension)
            return output.get("score") if isinstance(output, dict) else None

        verdict = evaluation.get("final_verdict")
        if verdict is None and isinstance(evaluation.get("verdict"), dict):
            verdict = evaluation["verdict"].get("final_verdict")

        rows.append({
            "Source": record.get("source_label", "Evaluation"),
            "Batch": record.get("source_name") or "—",
            "Created": record.get("created_at") or "Unavailable",
            "Question": payload.get("question", ""),
            "Relevance": score_for("relevance"),
            "Accuracy": score_for("accuracy"),
            "Hallucination safety": score_for("hallucination"),
            "Completeness": score_for("completeness"),
            "Overall": _overall_score(evaluation),
            "Verdict": verdict or "Unavailable",
            "Status": evaluation.get("evaluation_status") or record.get("status", "unknown"),
            "Record ID": record.get("record_id", "Unavailable"),
        })
    return rows



def dashboard_records_csv(records: list[dict[str, Any]]) -> str:
    """Export filtered unified dashboard rows with their source metadata."""
    output = io.StringIO(newline="")
    fields = [
        "record_id", "source_type", "batch_id", "source_name", "created_at",
        "row_number", "question", "submission_id", "evaluation_id",
        "evaluation_status", "relevance_score", "accuracy_score",
        "hallucination_score", "completeness_score", "overall_score",
        "final_verdict", "error",
    ]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()

    for record in records:
        evaluation = _evaluation_from_record(record)
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        results = evaluation.get("results") if isinstance(evaluation.get("results"), dict) else {}
        row = {
            "record_id": record.get("record_id"),
            "source_type": record.get("source_type"),
            "batch_id": record.get("batch_id"),
            "source_name": record.get("source_name"),
            "created_at": record.get("created_at"),
            "row_number": record.get("row_number"),
            "question": payload.get("question", ""),
            "submission_id": evaluation.get("submission_id"),
            "evaluation_id": evaluation.get("evaluation_id"),
            "evaluation_status": evaluation.get("evaluation_status") or record.get("status"),
            "overall_score": _overall_score(evaluation),
            "final_verdict": evaluation.get("final_verdict"),
            "error": record.get("error"),
        }
        for dimension in DASHBOARD_DIMENSIONS:
            output_item = results.get(dimension)
            row[f"{dimension}_score"] = (
                output_item.get("score") if isinstance(output_item, dict) else None
            )
        writer.writerow(row)

    return output.getvalue()
