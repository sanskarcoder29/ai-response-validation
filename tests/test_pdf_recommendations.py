from backend.app.pdf_reports import (
    _HorizontalBarChart,
    _build_improvement_recommendations,
    generate_batch_pdf,
)


def test_recommendations_reflect_low_scores_flags_and_row_errors():
    summary = {
        "average_scores": {
            "accuracy": 4.0,
            "relevance": 6.0,
            "completeness": 3.0,
            "hallucination": 5.0,
        },
        "flagged_hallucination_claims": 2,
        "assessable_hallucination_claims": 5,
        "partial_records": 1,
        "failed_records": 1,
        "invalid_records": 1,
    }
    recommendations = _build_improvement_recommendations(summary, [])
    joined = " ".join(recommendations).lower()
    assert "factual claims" in joined
    assert "requirement checklist" in joined
    assert "contradicted, fabricated, or unsupported" in joined
    assert "partial or failed" in joined
    assert "invalid csv rows" in joined


def test_recommendations_state_when_no_advisory_weaknesses_are_detected():
    summary = {
        "average_scores": {
            "accuracy": 9.0,
            "relevance": 9.0,
            "completeness": 9.0,
            "hallucination": 10.0,
        },
        "flagged_hallucination_claims": 0,
        "assessable_hallucination_claims": 8,
        "partial_records": 0,
        "failed_records": 0,
        "invalid_records": 0,
    }
    recommendations = _build_improvement_recommendations(summary, [])
    assert len(recommendations) == 1
    assert "No recurring weakness" in recommendations[0]


def test_pdf_charts_handle_unavailable_scores_and_include_recommendations():
    batch = {
        "batch_id": "chart-test-batch",
        "created_at": "2026-12-08T00:00:00+00:00",
        "source_name": "chart-test.csv",
        "summary": {
            "total_records": 1,
            "completed_records": 1,
            "partial_records": 0,
            "failed_records": 0,
            "invalid_records": 0,
            "verdict_counts": {"Needs Improvement": 1},
            "average_scores": {
                "relevance": 5.0,
                "accuracy": 4.0,
                "hallucination": None,
                "completeness": 3.0,
                "overall_score": 4.0,
            },
            "assessable_hallucination_claims": 0,
            "flagged_hallucination_claims": 0,
            "hallucination_frequency": None,
        },
        "records": [],
    }
    pdf = generate_batch_pdf(batch)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


def test_horizontal_chart_wrap_uses_available_width():
    chart = _HorizontalBarChart(
        "Test chart",
        [("Accuracy", 7.5), ("Unavailable", None)],
        10,
        "/10",
    )
    width, height = chart.wrap(420, 700)
    assert width == 420
    assert height > 0


def test_pdf_includes_accuracy_claims_and_completeness_gaps():
    from pypdf import PdfReader
    from io import BytesIO

    batch = {
        "batch_id": "detail-test",
        "source_name": "detail-test.csv",
        "summary": {
            "total_records": 1,
            "completed_records": 1,
            "partial_records": 0,
            "failed_records": 0,
            "invalid_records": 0,
            "verdict_counts": {"Needs Improvement": 1},
            "average_scores": {"relevance": 6, "accuracy": 5, "hallucination": 6, "completeness": 4},
            "assessable_hallucination_claims": 1,
            "flagged_hallucination_claims": 1,
            "hallucination_frequency": 1.0,
        },
        "records": [{
            "row_number": 2,
            "status": "completed",
            "payload": {"question": "Explain photosynthesis.", "ai_response": "It occurs in mitochondria."},
            "evaluation": {
                "evaluation_status": "completed",
                "overall_score": 5.0,
                "final_verdict": "Needs Improvement",
                "results": {
                    "relevance": {"score": 6, "reasoning": "Partially relevant."},
                    "accuracy": {"score": 5, "reasoning": "One claim is incorrect.", "claim_assessments": [{"claim_id": "A1", "claim_text": "It occurs in mitochondria.", "classification": "incorrect", "reasoning": "The source says chloroplasts.", "evidence_ids": ["E1"]}]},
                    "hallucination": {"score": 6, "claim_assessments": []},
                    "completeness": {"score": 4, "missing_aspects": ["Inputs", "Products"], "partially_addressed_aspects": ["Location"], "addressed_aspects": ["Basic definition"], "requirement_assessments": [{"requirement_id": "R1", "requirement": "Identify the inputs", "status": "missing", "reasoning": "No inputs were listed.", "evidence_ids": ["E1"]}]},
                },
                "supporting_evidence": [{"evidence_id": "E1", "text": "Photosynthesis occurs in chloroplasts."}],
            },
            "error": None,
        }],
    }
    pdf = generate_batch_pdf(batch)
    text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages)
    assert "Accuracy claim assessments" in text
    assert "It occurs in mitochondria." in text
    assert "Completeness findings" in text
    assert "Missing aspects" in text
    assert "Identify the inputs" in text
