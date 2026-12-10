from io import BytesIO

from pypdf import PdfReader

from backend.app.pdf_reports import _get_flagged_findings, generate_batch_pdf

UNSUPPORTED_CLAIM = (
    "Every green leaf produces exactly 5 grams of glucose per hour "
    "in all weather conditions."
)


def test_unsupported_flag_resolves_claim_text_from_hallucination_assessment():
    results = {
        "accuracy": {
            "claim_assessments": [
                {
                    "claim_id": "C5",
                    "claim_text": UNSUPPORTED_CLAIM,
                    "classification": "incorrect",
                }
            ]
        },
        "hallucination": {
            "claim_assessments": [
                {
                    "claim_id": "CLAIM-005",
                    "claim_text": UNSUPPORTED_CLAIM,
                    "classification": "insufficient_evidence",
                    "finding_types": ["unsupported"],
                    "evidence_ids": [],
                }
            ],
            "hallucination_flags": [
                {
                    "claim_id": "CLAIM-005",
                    "finding_type": "unsupported",
                    "reasoning": "The quantitative claim is not supported by the source.",
                    "evidence_ids": [],
                }
            ],
        },
    }

    findings = _get_flagged_findings(results)

    assert len(findings) == 1
    assert findings[0]["claim_id"] == "CLAIM-005"
    assert findings[0]["claim"] == UNSUPPORTED_CLAIM
    assert findings[0]["classification"] == "unsupported"
    assert "not supported by the source" in findings[0]["reasoning"]


def test_duplicate_contradicted_assessment_and_flag_are_merged_once():
    claim = "Photosynthesis mainly takes place in mitochondria."
    results = {
        "hallucination": {
            "claim_assessments": [
                {
                    "claim_id": "CLAIM-001",
                    "claim_text": claim,
                    "classification": "contradicted",
                    "reasoning": "The source states chloroplasts.",
                }
            ],
            "findings": [
                {
                    "claim_id": "CLAIM-001",
                    "finding_type": "contradicted",
                    "reasoning": "Contradicted by the supplied source.",
                }
            ],
        }
    }

    findings = _get_flagged_findings(results)

    assert len(findings) == 1
    assert findings[0]["claim"] == claim
    assert findings[0]["claim_id"] == "CLAIM-001"
    assert "contradicted" in findings[0]["classification"]
    assert "chloroplasts" in findings[0]["reasoning"]
    assert "supplied source" in findings[0]["reasoning"]


def test_distinct_flagged_claims_remain_separate():
    results = {
        "hallucination": {
            "claim_assessments": [
                {"claim_id": "CLAIM-001", "claim_text": "Claim one.", "classification": "contradicted"},
                {"claim_id": "CLAIM-002", "claim_text": "Claim two.", "classification": "contradicted"},
            ],
            "hallucination_flags": [
                {"claim_id": "CLAIM-001", "finding_type": "contradicted"},
                {"claim_id": "CLAIM-002", "finding_type": "contradicted"},
            ],
        }
    }

    findings = _get_flagged_findings(results)

    assert len(findings) == 2
    assert [finding["claim"] for finding in findings] == ["Claim one.", "Claim two."]


def test_generated_pdf_displays_flagged_claim_text_and_claim_id():
    batch = {
        "batch_id": "claim-text-fix",
        "source_name": "claim-text-fix.csv",
        "summary": {
            "total_records": 1,
            "completed_records": 1,
            "partial_records": 0,
            "failed_records": 0,
            "invalid_records": 0,
            "verdict_counts": {"Needs Improvement": 1},
            "average_scores": {
                "relevance": 8,
                "accuracy": 7,
                "hallucination": 6,
                "completeness": 10,
                "overall_score": 7.7,
            },
            "assessable_hallucination_claims": 5,
            "flagged_hallucination_claims": 1,
            "hallucination_frequency": 0.2,
        },
        "records": [
            {
                "row_number": 2,
                "status": "completed",
                "payload": {
                    "question": "Explain photosynthesis.",
                    "ai_response": "Mostly correct answer with one extra claim.",
                },
                "evaluation": {
                    "evaluation_status": "completed",
                    "overall_score": 7.7,
                    "final_verdict": "Needs Improvement",
                    "results": {
                        "relevance": {"score": 8},
                        "accuracy": {
                            "score": 7,
                            "claim_assessments": [
                                {"claim_id": "C5", "claim_text": UNSUPPORTED_CLAIM, "classification": "incorrect"}
                            ],
                        },
                        "hallucination": {
                            "score": 6,
                            "claim_assessments": [
                                {
                                    "claim_id": "CLAIM-005",
                                    "claim_text": UNSUPPORTED_CLAIM,
                                    "classification": "insufficient_evidence",
                                    "finding_types": ["unsupported"],
                                    "evidence_ids": [],
                                }
                            ],
                            "hallucination_flags": [
                                {
                                    "claim_id": "CLAIM-005",
                                    "finding_type": "unsupported",
                                    "reasoning": "The claim has no supporting source evidence.",
                                    "evidence_ids": [],
                                }
                            ],
                        },
                        "completeness": {"score": 10},
                    },
                    "supporting_evidence": [
                        {"evidence_id": "SOURCE-DOC-001", "text": "Photosynthesis occurs in chloroplasts."}
                    ],
                },
                "error": None,
            }
        ],
    }

    pdf_bytes = generate_batch_pdf(batch)
    extracted = "\n".join(
        page.extract_text() or ""
        for page in PdfReader(BytesIO(pdf_bytes)).pages
    )

    assert UNSUPPORTED_CLAIM in extracted
    assert "CLAIM-005" in extracted
    assert "Claim text unavailable" not in extracted
    assert "Total flagged findings: 1" in extracted
