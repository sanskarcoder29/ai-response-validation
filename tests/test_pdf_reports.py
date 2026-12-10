
import re

import pytest

from backend.app.pdf_reports import (
    _get_flagged_findings,
    _format_score,
    generate_batch_pdf,
)


@pytest.fixture
def sample_batch():
    return {
        "batch_id": "test-batch-001",
        "created_at": "2026-12-07T10:00:00+00:00",
        "source_name": "sample.csv",
        "summary": {
            "total_records": 2,
            "completed_records": 1,
            "partial_records": 0,
            "failed_records": 0,
            "invalid_records": 1,
            "verdict_counts": {
                "Pass": 1,
            },
            "average_scores": {
                "relevance": 9.0,
                "accuracy": 8.5,
                "hallucination": 10.0,
                "completeness": 9.0,
                "overall_score": 9.0,
            },
            "assessable_hallucination_claims": 2,
            "flagged_hallucination_claims": 0,
            "hallucination_frequency": 0.0,
        },
        "records": [
            {
                "row_number": 2,
                "status": "completed",
                "payload": {
                    "question": "What is the capital of France?",
                    "ai_response": "Paris is the capital of France.",
                },
                "evaluation": {
                    "evaluation_status": "completed",
                    "submission_id": "submission-001",
                    "evaluation_id": "evaluation-001",
                    "overall_score": 9.0,
                    "final_verdict": "Pass",
                    "results": {
                        "relevance": {
                            "score": 9.0,
                            "status": "completed",
                        },
                        "accuracy": {
                            "score": 8.5,
                            "status": "completed",
                        },
                        "hallucination": {
                            "score": 10.0,
                            "status": "completed",
                            "claim_assessments": [
                                {
                                    "classification": "supported",
                                    "claim": "Paris is the capital.",
                                }
                            ],
                        },
                        "completeness": {
                            "score": 9.0,
                            "status": "completed",
                        },
                    },
                    "critical_issues": [],
                    "major_issues": [],
                },
                "error": None,
            },
            {
                "row_number": 3,
                "status": "invalid",
                "payload": {
                    "question": "Invalid question?",
                    "ai_response": "",
                },
                "evaluation": None,
                "error": "Blank AI response",
            },
        ],
    }


def test_generate_batch_pdf_returns_valid_pdf(sample_batch):
    pdf = generate_batch_pdf(sample_batch)

    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


def test_generate_pdf_with_empty_batch():
    batch = {
        "batch_id": "empty-batch",
        "source_name": "empty.csv",
        "summary": {
            "total_records": 0,
            "average_scores": {},
            "verdict_counts": {},
        },
        "records": [],
    }

    pdf = generate_batch_pdf(batch)

    assert pdf.startswith(b"%PDF-")


def test_generate_pdf_handles_unavailable_scores():
    batch = {
        "batch_id": "partial-batch",
        "source_name": "partial.csv",
        "summary": {
            "total_records": 1,
            "completed_records": 1,
            "average_scores": {
                "relevance": 10.0,
                "accuracy": None,
                "hallucination": None,
                "completeness": 8.0,
                "overall_score": 9.0,
            },
            "verdict_counts": {
                "Needs Improvement": 1,
            },
            "assessable_hallucination_claims": 0,
            "flagged_hallucination_claims": 0,
            "hallucination_frequency": None,
        },
        "records": [
            {
                "row_number": 2,
                "status": "partial",
                "payload": {
                    "question": "What is AI?",
                    "ai_response": "AI is a field of computer science.",
                },
                "evaluation": {
                    "evaluation_status": "partial",
                    "overall_score": 9.0,
                    "final_verdict": "Needs Improvement",
                    "results": {
                        "relevance": {"score": 10.0},
                        "accuracy": {"score": None},
                        "hallucination": {
                            "score": None,
                            "status": "insufficient_evidence",
                        },
                        "completeness": {"score": 8.0},
                    },
                },
                "error": None,
            }
        ],
    }

    pdf = generate_batch_pdf(batch)

    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


def test_flagged_finding_detection():
    evaluation_data = {
        "hallucination": {
            "claim_assessments": [
                {
                    "classification": "supported",
                    "claim": "Supported claim",
                },
                {
                    "classification": "contradicted",
                    "claim": "Contradicted claim",
                    "reasoning": "Conflicts with the source.",
                    "supporting_evidence": "Source passage.",
                },
                {
                    "classification": "fabricated",
                    "claim": "Fabricated claim",
                },
                {
                    "classification": "unsupported",
                    "claim": "Unsupported claim",
                },
            ]
        }
    }

    findings = _get_flagged_findings(evaluation_data)

    assert len(findings) == 3

    classifications = {
        finding["classification"] for finding in findings
    }

    assert classifications == {
        "contradicted",
        "fabricated",
        "unsupported",
    }


def test_score_formatting_preserves_unavailable_values():
    assert _format_score(10) == "10.00 / 10"
    assert _format_score(8.5) == "8.50 / 10"
    assert _format_score(None) == "Unavailable"
    assert _format_score("10") == "Unavailable"


def test_generate_pdf_with_flagged_claims(sample_batch):
    evaluation = sample_batch["records"][0]["evaluation"]

    evaluation["results"]["hallucination"]["claim_assessments"].append(
        {
            "classification": "contradicted",
            "claim": "A conflicting claim",
            "reasoning": "The statement conflicts with the source.",
            "supporting_evidence": "Source evidence.",
        }
    )

    pdf = generate_batch_pdf(sample_batch)

    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


def test_generate_multi_page_pdf():
    records = []

    for index in range(1, 26):
        records.append(
            {
                "row_number": index + 1,
                "status": "completed",
                "payload": {
                    "question": (
                        f"What is artificial intelligence? "
                        f"Record number {index}. "
                    ) * 8,
                    "ai_response": (
                        "Artificial intelligence is the simulation "
                        "of human intelligence by machines. "
                    ) * 12,
                },
                "evaluation": {
                    "evaluation_status": "completed",
                    "overall_score": 9.0,
                    "final_verdict": "Pass",
                    "results": {
                        "relevance": {"score": 9.0},
                        "accuracy": {"score": 9.0},
                        "hallucination": {"score": 9.0},
                        "completeness": {"score": 9.0},
                    },
                },
                "error": None,
            }
        )

    batch = {
        "batch_id": "multi-page-batch",
        "source_name": "large.csv",
        "summary": {
            "total_records": 25,
            "completed_records": 25,
            "average_scores": {
                "relevance": 9.0,
                "accuracy": 9.0,
                "hallucination": 9.0,
                "completeness": 9.0,
                "overall_score": 9.0,
            },
            "verdict_counts": {"Pass": 25},
        },
        "records": records,
    }

    pdf = generate_batch_pdf(batch)

    assert pdf.startswith(b"%PDF-")

    page_count = len(
        re.findall(rb"/Type\s*/Page\b", pdf)
    )

    assert page_count >= 2


def test_generate_pdf_rejects_invalid_batch():
    with pytest.raises(TypeError):
        generate_batch_pdf("not-a-dictionary")


def test_generate_pdf_rejects_invalid_records():
    batch = {
        "batch_id": "invalid-batch",
        "summary": {},
        "records": "not-a-list",
    }

    with pytest.raises(TypeError):
        generate_batch_pdf(batch)
