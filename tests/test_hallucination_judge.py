import pytest
from pydantic import ValidationError

from backend.agents.hallucination_judge import (
    HallucinationClaimAssessment,
    HallucinationClaimClassification,
    HallucinationEvaluation,
    HallucinationEvaluationStatus,
    HallucinationEvidenceInput,
    HallucinationFindingType,
    HallucinationFlag,
    HallucinationJudgeInput,
    build_evaluation_prompt,
    build_response_schema,
    parse_json_response,
)


def test_input_normalizes_fields_and_builds_reserved_evidence_ids():
    data = HallucinationJudgeInput(
        question="  What is water? ",
        ai_response=" Water is H2O. ",
        reference_answer=" H2O. ",
        source_document="Water contains hydrogen and oxygen.",
        supporting_evidence=[{"evidence_id": "E1", "text": "A water molecule is H2O."}],
    )
    assert data.question == "What is water?"
    assert [item.evidence_id for item in data.effective_evidence()] == [
        "E1", "REFERENCE_ANSWER", "USER_SOURCE"
    ]


def test_input_rejects_blank_required_fields():
    with pytest.raises(ValidationError):
        HallucinationJudgeInput(question="  ", ai_response="response")
    with pytest.raises(ValidationError):
        HallucinationJudgeInput(question="valid question", ai_response="  ")


def test_input_rejects_duplicate_and_reserved_evidence_ids():
    with pytest.raises(ValidationError):
        HallucinationJudgeInput(
            question="What is water?", ai_response="H2O.",
            supporting_evidence=[
                {"evidence_id": "E1", "text": "one"},
                {"evidence_id": "E1", "text": "two"},
            ],
        )
    with pytest.raises(ValidationError):
        HallucinationJudgeInput(
            question="What is water?", ai_response="H2O.",
            supporting_evidence=[{"evidence_id": "REFERENCE_ANSWER", "text": "reserved"}],
        )


def test_supported_claim_cannot_have_finding_type():
    with pytest.raises(ValidationError):
        HallucinationClaimAssessment(
            claim_id="C1", claim_text="Water is H2O.",
            classification="supported", reasoning="Evidence supports it.",
            evidence_ids=["E1"], finding_types=["unsupported"],
        )


def test_contradicted_claim_requires_contradicted_finding():
    with pytest.raises(ValidationError):
        HallucinationClaimAssessment(
            claim_id="C1", claim_text="2+2=5", classification="contradicted",
            reasoning="Evidence says 4.", evidence_ids=["E1"], finding_types=[],
        )


def test_fabricated_requires_contradicted_classification():
    with pytest.raises(ValidationError):
        HallucinationClaimAssessment(
            claim_id="C1", claim_text="Invented fact", classification="insufficient_evidence",
            reasoning="Not in source.", evidence_ids=["E1"], finding_types=["fabricated"],
        )


def test_valid_completed_evaluation():
    claim = HallucinationClaimAssessment(
        claim_id="C1", claim_text="Water is H2O.", classification="supported",
        reasoning="E1 states the formula.", evidence_ids=["E1"], finding_types=[],
    )
    result = HallucinationEvaluation(
        score=10, reasoning="The only material claim is directly supported.",
        claim_assessments=[claim], hallucination_flags=[], supporting_evidence=["E1"],
        issues=[], evaluation_status="completed", evidence_coverage=1.0,
    )
    assert result.score == 10
    assert result.rubric_version == "m2.1-v1"


def test_insufficient_evidence_requires_null_score():
    result = HallucinationEvaluation(
        score=None, reasoning="No evidence is available.", claim_assessments=[],
        hallucination_flags=[], supporting_evidence=[], issues=["No evidence"],
        evaluation_status="insufficient_evidence", evidence_coverage=0.0,
    )
    assert result.score is None
    with pytest.raises(ValidationError):
        HallucinationEvaluation(
            score=0, reasoning="No evidence is available.", claim_assessments=[],
            hallucination_flags=[], supporting_evidence=[], issues=[],
            evaluation_status="insufficient_evidence", evidence_coverage=0.0,
        )


def test_assessable_status_requires_numeric_score():
    with pytest.raises(ValidationError):
        HallucinationEvaluation(
            score=None, reasoning="Claims reviewed.", claim_assessments=[],
            hallucination_flags=[], supporting_evidence=[], issues=[],
            evaluation_status="completed", evidence_coverage=1.0,
        )


def test_partially_assessable_requires_assessable_and_insufficient_claims():
    supported = HallucinationClaimAssessment(
        claim_id="C1", claim_text="Supported claim", classification="supported",
        reasoning="E1 supports it.", evidence_ids=["E1"], finding_types=[],
    )
    unknown = HallucinationClaimAssessment(
        claim_id="C2", claim_text="Unknown claim", classification="insufficient_evidence",
        reasoning="E1 does not establish it.", evidence_ids=["E1"], finding_types=["unsupported"],
    )
    flag = HallucinationFlag(
        claim_id="C2", finding_type="unsupported", reasoning="No support in available evidence.",
        evidence_ids=["E1"],
    )
    result = HallucinationEvaluation(
        score=8, reasoning="One claim is supported; one cannot be established.",
        claim_assessments=[supported, unknown], hallucination_flags=[flag],
        supporting_evidence=["E1"], issues=["C2 needs verification."],
        evaluation_status="partially_assessable", evidence_coverage=0.5,
    )
    assert result.evaluation_status == HallucinationEvaluationStatus.PARTIALLY_ASSESSABLE


def test_flag_must_match_claim_finding():
    claim = HallucinationClaimAssessment(
        claim_id="C1", claim_text="Water is made of nitrogen.", classification="contradicted",
        reasoning="Evidence conflicts.", evidence_ids=["E1"], finding_types=["contradicted"],
    )
    wrong_flag = HallucinationFlag(
        claim_id="C1", finding_type="unsupported", reasoning="Wrong flag type.", evidence_ids=["E1"]
    )
    with pytest.raises(ValidationError):
        HallucinationEvaluation(
            score=1, reasoning="Contradicted claim.", claim_assessments=[claim],
            hallucination_flags=[wrong_flag], supporting_evidence=["E1"], issues=[],
            evaluation_status="completed", evidence_coverage=1.0,
        )


def test_completed_status_cannot_include_insufficient_claim():
    claim = HallucinationClaimAssessment(
        claim_id="C1", claim_text="Unknown fact", classification="insufficient_evidence",
        reasoning="No evidence establishes it.", evidence_ids=["E1"], finding_types=[],
    )
    with pytest.raises(ValidationError):
        HallucinationEvaluation(
            score=5, reasoning="Partially known.", claim_assessments=[claim],
            hallucination_flags=[], supporting_evidence=["E1"], issues=[],
            evaluation_status="completed", evidence_coverage=0.0,
        )


def test_response_schema_has_claim_level_fields_and_score_range():
    schema = build_response_schema()
    assert schema["properties"]["score"]["minimum"] == 0
    assert schema["properties"]["score"]["maximum"] == 10
    assert "hallucination_flags" in schema["properties"]
    assert "finding_types" in schema["properties"]["claim_assessments"]["items"]["properties"]


def test_prompt_preserves_evidence_ids_and_cautions_against_false_hallucinations():
    data = HallucinationJudgeInput(
        question="What is water?", ai_response="Water is H2O.",
        supporting_evidence=[{"evidence_id": "E7", "text": "Water has formula H2O."}],
    )
    prompt = build_evaluation_prompt(data)
    assert '"E7"' in prompt
    assert "does NOT prove it false" in prompt
    assert "Retrieval similarity alone is not proof" in prompt


def test_parse_valid_json():
    assert parse_json_response('{"score": 9}') == {"score": 9}


def test_parse_json_code_fence():
    assert parse_json_response('```json\n{"score": 9}\n```') == {"score": 9}


def test_parse_invalid_json_raises():
    with pytest.raises(RuntimeError, match="invalid JSON"):
        parse_json_response("not json")


def test_parse_non_object_json_raises():
    with pytest.raises(RuntimeError, match="JSON object"):
        parse_json_response('["not", "object"]')


def test_evidence_id_lists_must_be_unique():
    with pytest.raises(ValidationError):
        HallucinationEvaluation(
            score=10, reasoning="Fine.", claim_assessments=[], hallucination_flags=[],
            supporting_evidence=["E1", "E1"], issues=[],
            evaluation_status="completed", evidence_coverage=1.0,
        )


def test_claim_evidence_ids_must_be_unique():
    with pytest.raises(ValidationError):
        HallucinationClaimAssessment(
            claim_id="C1", claim_text="Water is H2O.", classification="supported",
            reasoning="Evidence supports it.", evidence_ids=["E1", "E1"], finding_types=[],
        )


def test_duplicate_hallucination_flags_are_rejected():
    claim = HallucinationClaimAssessment(
        claim_id="C1", claim_text="The earth is flat.", classification="contradicted",
        reasoning="Reference evidence says otherwise.", evidence_ids=["E1"],
        finding_types=["contradicted"],
    )
    flag = HallucinationFlag(
        claim_id="C1", finding_type="contradicted", reasoning="Conflicts with E1.",
        evidence_ids=["E1"],
    )
    with pytest.raises(ValidationError):
        HallucinationEvaluation(
            score=0, reasoning="The main claim is contradicted.", claim_assessments=[claim],
            hallucination_flags=[flag, flag], supporting_evidence=["E1"], issues=[],
            evaluation_status="completed", evidence_coverage=1.0,
        )


def test_live_status_normalization_uses_claim_classifications():
    from backend.agents.hallucination_judge import (
        _normalize_evaluation_status,
    )

    supported = {"classification": "supported"}
    contradicted = {"classification": "contradicted"}
    insufficient = {"classification": "insufficient_evidence"}

    completed = _normalize_evaluation_status({
        "score": 9,
        "evaluation_status": "partially_assessable",
        "claim_assessments": [supported, contradicted],
    })
    assert completed["evaluation_status"] == "completed"
    assert completed["score"] == 9

    partial = _normalize_evaluation_status({
        "score": 6,
        "evaluation_status": "completed",
        "claim_assessments": [supported, insufficient],
    })
    assert partial["evaluation_status"] == "partially_assessable"
    assert partial["score"] == 6

    unavailable = _normalize_evaluation_status({
        "score": 3,
        "evaluation_status": "partially_assessable",
        "claim_assessments": [insufficient],
    })
    assert unavailable["evaluation_status"] == "insufficient_evidence"
    assert unavailable["score"] is None

    empty = _normalize_evaluation_status({
        "score": 3,
        "evaluation_status": "completed",
        "claim_assessments": [],
    })
    assert empty["evaluation_status"] == "insufficient_evidence"
    assert empty["score"] is None
