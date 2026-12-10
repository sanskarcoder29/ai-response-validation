from frontend.batch_utils import (
    aggregate_batch_results,
    batch_results_csv,
    parse_batch_csv,
)


def test_parse_valid_csv_with_optional_columns_and_bom():
    content = (
        "\ufeffquestion,ai_response,reference_answer,source_document\n"
        '"What is photosynthesis?","Plants convert light into energy.","A process.","Plants use sunlight."\n'
    )
    parsed = parse_batch_csv(content)
    assert parsed["error"] is None
    assert parsed["valid_rows"] == 1
    assert parsed["invalid_rows"] == 0
    assert parsed["rows"][0]["payload"]["reference_answer"] == "A process."
    assert parsed["rows"][0]["payload"]["source_document"] == "Plants use sunlight."


def test_parse_requires_question_and_response_headers():
    parsed = parse_batch_csv("question,reference_answer\nWhat is AI?,A field\n")
    assert "ai_response" in parsed["error"]


def test_parse_marks_blank_required_values_invalid_without_rejecting_file():
    parsed = parse_batch_csv(
        "question,ai_response\n"
        '"What is AI?",\n'
        '"What is ML?","A field of AI."\n'
    )
    assert parsed["total_rows"] == 2
    assert parsed["valid_rows"] == 1
    assert parsed["invalid_rows"] == 1
    assert parsed["rows"][0]["status"] == "invalid"


def test_parse_rejects_duplicate_normalized_headers():
    parsed = parse_batch_csv("question,Question,ai_response\nA question,Other,An answer\n")
    assert "duplicate" in parsed["error"].lower()


def test_parse_rejects_non_utf8_bytes():
    parsed = parse_batch_csv(b"question,ai_response\n\xff,answer\n")
    assert "UTF-8" in parsed["error"]


def test_parse_rejects_empty_file():
    assert parse_batch_csv(" \n")["error"]


def test_aggregate_scores_verdicts_and_hallucination_frequency():
    records = [
        {
            "row_number": 2,
            "status": "completed",
            "evaluation": {
                "evaluation_status": "completed",
                "overall_score": 8.0,
                "final_verdict": "Pass",
                "results": {
                    "relevance": {"score": 10},
                    "accuracy": {"score": 8},
                    "hallucination": {
                        "score": 6,
                        "claim_assessments": [
                            {"claim_id": "c1", "classification": "supported"},
                            {"claim_id": "c2", "classification": "contradicted"},
                        ],
                    },
                    "completeness": {"score": 8},
                },
            },
        },
        {
            "row_number": 3,
            "status": "partial",
            "evaluation": {
                "evaluation_status": "partial",
                "overall_score": 6.0,
                "final_verdict": "Needs Improvement",
                "results": {
                    "relevance": {"score": 6},
                    "accuracy": {"score": 4},
                    "hallucination": {"score": None},
                    "completeness": {"score": 6},
                },
            },
        },
        {"row_number": 4, "status": "invalid", "error": "blank question"},
    ]
    summary = aggregate_batch_results(records)
    assert summary["total_records"] == 3
    assert summary["completed_records"] == 1
    assert summary["partial_records"] == 1
    assert summary["invalid_records"] == 1
    assert summary["average_scores"]["relevance"] == 8
    assert summary["average_scores"]["overall_score"] == 7
    assert summary["verdict_counts"] == {"Pass": 1, "Needs Improvement": 1}
    assert summary["assessable_hallucination_claims"] == 2
    assert summary["flagged_hallucination_claims"] == 1
    assert summary["hallucination_frequency"] == 0.5


def test_aggregate_handles_missing_scores_and_empty_records():
    summary = aggregate_batch_results([])
    assert summary["total_records"] == 0
    assert summary["average_scores"]["overall_score"] is None
    assert summary["hallucination_frequency"] is None


def test_batch_csv_export_includes_ids_scores_and_errors():
    report = batch_results_csv([
        {
            "row_number": 2,
            "status": "completed",
            "evaluation": {
                "submission_id": "sub-1",
                "evaluation_id": "eval-1",
                "evaluation_status": "completed",
                "overall_score": 9.0,
                "final_verdict": "Pass",
                "results": {"relevance": {"score": 9}},
            },
        },
        {"row_number": 3, "status": "invalid", "error": "blank question"},
    ])
    assert "eval-1" in report
    assert "relevance_score" in report
    assert "blank question" in report

def test_batch_results_table_includes_question_ids_and_scores():
    from frontend.batch_utils import batch_results_table

    rows = batch_results_table([
        {
            "row_number": 2,
            "status": "completed",
            "payload": {"question": "What is the capital of France?"},
            "evaluation": {
                "submission_id": "sub-123",
                "evaluation_id": "eval-123",
                "overall_score": 9.25,
                "final_verdict": "Pass",
                "results": {
                    "relevance": {"score": 10},
                    "accuracy": {"score": 9},
                    "hallucination": {"score": 10},
                    "completeness": {"score": 8},
                },
            },
        },
        {
            "row_number": 3,
            "status": "invalid",
            "payload": {"question": "A second question?"},
            "error": "Required field is blank.",
        },
    ])

    assert len(rows) == 2
    assert rows[0]["Question"] == "What is the capital of France?"
    assert rows[0]["Response ID"] == "sub-123"
    assert rows[0]["Relevance"] == 10
    assert rows[0]["Accuracy"] == 9
    assert rows[0]["Hallucination safety"] == 10
    assert rows[0]["Completeness"] == 8
    assert rows[0]["Overall score"] == 9.25
    assert rows[0]["Verdict"] == "Pass"
    assert rows[1]["Status"] == "invalid"
    assert rows[1]["Response ID"] == "Unavailable"


def test_batch_csv_export_includes_question_and_response_id():
    import csv
    import io

    report = batch_results_csv([
        {
            "row_number": 2,
            "status": "completed",
            "payload": {"question": "What is the capital of France?"},
            "evaluation": {
                "submission_id": "sub-123",
                "evaluation_id": "eval-123",
                "evaluation_status": "completed",
                "overall_score": 9.25,
                "final_verdict": "Pass",
                "results": {"relevance": {"score": 10}},
            },
        }
    ])
    row = next(csv.DictReader(io.StringIO(report)))
    assert row["question"] == "What is the capital of France?"
    assert row["response_id"] == "sub-123"
    assert row["submission_id"] == "sub-123"
    assert row["evaluation_id"] == "eval-123"


def test_parse_accepts_100_rows_and_rejects_101_rows():
    header = "question,ai_response\n"
    rows_100 = "".join(
        f'"Question number {i}?","Answer number {i}."\n'
        for i in range(100)
    )
    accepted = parse_batch_csv(header + rows_100)
    assert accepted["error"] is None
    assert accepted["total_rows"] == 100
    assert accepted["valid_rows"] == 100

    rows_101 = rows_100 + '"Question number 100?","Answer number 100."\n'
    rejected = parse_batch_csv(header + rows_101)
    assert "more than 100" in rejected["error"]


def test_parse_rejects_csv_over_5_mb():
    from frontend.batch_utils import MAX_CSV_BYTES

    parsed = parse_batch_csv(b"x" * (MAX_CSV_BYTES + 1))
    assert "5 MB" in parsed["error"]


def test_batch_aggregation_counts_failed_and_invalid_rows_independently():
    summary = aggregate_batch_results([
        {
            "row_number": 2,
            "status": "completed",
            "evaluation": {
                "evaluation_status": "completed",
                "overall_score": 8.0,
                "final_verdict": "Pass",
                "results": {"relevance": {"score": 8}},
            },
        },
        {
            "row_number": 3,
            "status": "error",
            "evaluation": None,
            "error": "Connection timed out",
        },
        {
            "row_number": 4,
            "status": "invalid",
            "evaluation": None,
            "error": "Blank AI response",
        },
    ])

    assert summary["total_records"] == 3
    assert summary["completed_records"] == 1
    assert summary["failed_records"] == 1
    assert summary["invalid_records"] == 1
    assert summary["verdict_counts"] == {"Pass": 1}


def test_claim_counts_deduplicate_assessments_and_flags():
    from frontend.batch_utils import _claim_counts

    hallucination_result = {
        "claim_assessments": [
            {
                "claim_id": "C1",
                "classification": "supported",
                "finding_types": [],
            },
            {
                "claim_id": "C2",
                "classification": "insufficient_evidence",
                "finding_types": ["unsupported"],
            },
            {
                "claim_id": "C3",
                "classification": "insufficient_evidence",
                "finding_types": [],
            },
        ],
        "hallucination_flags": [
            {
                "claim_id": "C2",
                "finding_type": "unsupported",
                "reasoning": "No source supports the claim.",
            }
        ],
    }

    # C1 is supported, C2 is explicitly unsupported, and C3 is only
    # insufficiently evidenced. The C2 flag must not count as another claim.
    assert _claim_counts(hallucination_result) == (2, 1)


def test_claim_counts_flag_only_legacy_result_once():
    from frontend.batch_utils import _claim_counts

    result = {
        "hallucination_flags": [
            {
                "claim_id": "legacy-C1",
                "finding_type": "contradicted",
                "reasoning": "Conflicts with the evidence.",
            }
        ]
    }

    assert _claim_counts(result) == (1, 1)
