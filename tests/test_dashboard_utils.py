from frontend.batch_utils import (
    dashboard_completeness_summary,
    dashboard_dimension_distribution,
    dashboard_issue_summary,
    dashboard_records_table,
    filter_dashboard_records,
)


def _record(
    record_id,
    *,
    source="single",
    batch_id=None,
    verdict="Pass",
    overall=9.0,
    status="completed",
    relevance=9.0,
    accuracy=9.0,
    hallucination=9.0,
    completeness=9.0,
    completeness_details=None,
    hallucination_details=None,
    issues=None,
):
    results = {
        "relevance": {"score": relevance},
        "accuracy": {"score": accuracy, "issues": issues or []},
        "hallucination": {
            "score": hallucination,
            **(hallucination_details or {}),
        },
        "completeness": {
            "score": completeness,
            **(completeness_details or {}),
        },
    }
    return {
        "record_id": record_id,
        "source_type": source,
        "source_label": "Batch evaluation" if source == "batch" else "Single evaluation",
        "batch_id": batch_id,
        "source_name": "test.csv" if batch_id else None,
        "created_at": "2026-12-07T10:00:00+00:00",
        "status": status,
        "payload": {"question": f"Question for {record_id}?"},
        "evaluation": {
            "evaluation_id": record_id,
            "evaluation_status": status,
            "overall_score": overall,
            "final_verdict": verdict,
            "results": results,
        },
    }


def test_filter_dashboard_records_by_source_verdict_score_batch_and_status():
    records = [
        _record("single-pass", source="single", overall=9.0, verdict="Pass"),
        _record("batch-fail", source="batch", batch_id="batch-1", overall=3.0, verdict="Fail", accuracy=2.0),
        _record("batch-partial", source="batch", batch_id="batch-2", overall=6.0, verdict="Needs Improvement", status="partial"),
    ]

    assert [r["record_id"] for r in filter_dashboard_records(records, source_type="single")] == ["single-pass"]
    assert [r["record_id"] for r in filter_dashboard_records(records, verdict="Fail")] == ["batch-fail"]
    assert [r["record_id"] for r in filter_dashboard_records(records, min_score=5.0, max_score=7.0)] == ["batch-partial"]
    assert [r["record_id"] for r in filter_dashboard_records(records, batch_id="batch-1")] == ["batch-fail"]
    assert [r["record_id"] for r in filter_dashboard_records(records, evaluation_status="partial")] == ["batch-partial"]


def test_filter_excludes_unscored_records_only_when_score_filter_is_narrowed():
    records = [_record("scored"), _record("unscored", overall=None)]
    assert len(filter_dashboard_records(records)) == 2
    assert [r["record_id"] for r in filter_dashboard_records(records, min_score=1, max_score=10)] == ["scored"]


def test_dimension_distribution_counts_bands_and_ignores_missing_scores():
    records = [
        _record("low", relevance=1.0, accuracy=3.0, hallucination=None, completeness=5.0),
        _record("high", relevance=10.0, accuracy=8.0, hallucination=9.0, completeness=8.0),
    ]
    rows = dashboard_dimension_distribution(records)
    relevance = {r["Score range"]: r["Responses"] for r in rows if r["Dimension"] == "Relevance"}
    accuracy = {r["Score range"]: r["Responses"] for r in rows if r["Dimension"] == "Accuracy"}
    hallucination = {r["Score range"]: r["Responses"] for r in rows if r["Dimension"] == "Hallucination safety"}

    assert relevance["0–2"] == 1
    assert relevance["8–10"] == 1
    assert accuracy["2–4"] == 1
    assert accuracy["8–10"] == 1
    assert sum(hallucination.values()) == 1


def test_completeness_summary_deduplicates_missing_and_partial_requirement_text():
    records = [
        _record(
            "gap",
            completeness_details={
                "missing_aspects": ["Explain the role of sunlight."],
                "omissions": ["Explain the role of sunlight."],
                "partially_addressed_aspects": ["Describe the products."],
                "requirement_assessments": [
                    {"requirement": "Explain the location.", "status": "missing"},
                    {"requirement": "Describe the products.", "status": "partially_addressed"},
                ],
            },
        ),
        _record("complete"),
    ]

    summary = dashboard_completeness_summary(records)
    assert summary["responses_with_gaps"] == 1
    assert summary["missing_aspect_count"] == 2
    assert summary["partially_addressed_count"] == 1
    assert {row["Aspect"] for row in summary["top_gaps"]} == {
        "Explain the role of sunlight.",
        "Explain the location.",
        "Partially addressed: Describe the products.",
    }


def test_issue_summary_reports_low_dimension_scores_and_flagged_claims():
    records = [
        _record(
            "problem",
            relevance=2.0,
            accuracy=1.0,
            completeness=4.0,
            completeness_details={"missing_aspects": ["Explain the products."]},
            hallucination_details={
                "claim_assessments": [
                    {"claim_id": "c1", "classification": "contradicted", "claim": "Plants do not need sunlight."}
                ],
                "hallucination_flags": [
                    {"claim_id": "c1", "finding_type": "contradicted", "claim": "Plants do not need sunlight."}
                ],
            },
            issues=["Incorrect process location."],
        ),
        _record("healthy"),
    ]

    summary = dashboard_issue_summary(records)
    assert summary["low_accuracy_responses"] == 1
    assert summary["low_relevance_responses"] == 1
    assert summary["incomplete_responses"] == 1
    assert summary["responses_with_flagged_claims"] == 1
    assert summary["flagged_claims"] == 1
    assert {row["Issue"] for row in summary["common_issues"]} == {
        "Incorrect process location.",
        "Explain the products.",
    }


def test_dashboard_records_table_exposes_source_scores_and_drilldown_id():
    rows = dashboard_records_table([
        _record("single-001", source="single", verdict="Pass", overall=9.5)
    ])
    assert rows[0]["Source"] == "Single evaluation"
    assert rows[0]["Question"] == "Question for single-001?"
    assert rows[0]["Overall"] == 9.5
    assert rows[0]["Record ID"] == "single-001"


def test_dashboard_csv_preserves_single_and_batch_source_metadata():
    import csv
    import io
    from frontend.batch_utils import dashboard_records_csv

    records = [
        _record("single-1", source="single"),
        _record("batch-1", source="batch", batch_id="batch-id"),
    ]
    rows = list(csv.DictReader(io.StringIO(dashboard_records_csv(records))))
    assert rows[0]["source_type"] == "single"
    assert rows[0]["batch_id"] == ""
    assert rows[0]["evaluation_id"] == "single-1"
    assert rows[1]["source_type"] == "batch"
    assert rows[1]["batch_id"] == "batch-id"
    assert rows[1]["evaluation_id"] == "batch-1"
