import pytest
from pydantic import ValidationError

from backend.agents.accuracy_judge import (
    AccuracyClaimAssessment,
    AccuracyClaimClassification,
    AccuracyEvaluation,
    AccuracyEvaluationStatus,
    AccuracyJudgeInput,
    build_evaluation_prompt,
    build_response_schema,
    evaluate_accuracy,
    parse_json_response,
)


def test_input_strips_required_and_optional_text():
    data = AccuracyJudgeInput(
        question="  What is Python?  ",
        ai_response="  Python is a programming language.  ",
        reference_answer="  A programming language.  ",
    )
    assert data.question == "What is Python?"
    assert data.ai_response == "Python is a programming language."
    assert data.reference_answer == "A programming language."


def test_input_rejects_blank_question_and_response():
    with pytest.raises(ValidationError):
        AccuracyJudgeInput(question="   ", ai_response="A response")
    with pytest.raises(ValidationError):
        AccuracyJudgeInput(question="What is AI?", ai_response="   ")


def test_input_rejects_duplicate_evidence_ids():
    with pytest.raises(ValidationError):
        AccuracyJudgeInput(
            question="What is Python?",
            ai_response="Python is a language.",
            supporting_evidence=[
                {"evidence_id": "E1", "text": "Python is a language."},
                {"evidence_id": "E1", "text": "Python is used for programming."},
            ],
        )


def test_category_enum_has_expected_labels():
    assert AccuracyClaimClassification.CORRECT.value == "correct"
    assert AccuracyClaimClassification.PARTIALLY_CORRECT.value == "partially_correct"
    assert AccuracyClaimClassification.INCORRECT.value == "incorrect"
    assert AccuracyClaimClassification.INSUFFICIENT_EVIDENCE.value == "insufficient_evidence"


def test_completed_evaluation_requires_numeric_score():
    with pytest.raises(ValidationError):
        AccuracyEvaluation(
            score=None,
            reasoning="Some claims were assessed.",
            evaluation_status="completed",
        )


def test_insufficient_evidence_requires_null_score():
    with pytest.raises(ValidationError):
        AccuracyEvaluation(
            score=0,
            reasoning="No reference was available.",
            evaluation_status="insufficient_evidence",
        )


def test_response_schema_contains_expected_fields():
    schema = build_response_schema()
    assert schema["type"] == "object"
    assert schema["properties"]["score"]["nullable"] is True
    assert "claim_assessments" in schema["properties"]
    assert "supporting_evidence" in schema["properties"]


def test_prompt_includes_question_reference_and_evidence():
    data = AccuracyJudgeInput(
        question="What is two plus two?",
        ai_response="Two plus two equals four.",
        reference_answer="Four.",
        supporting_evidence=[{"evidence_id": "E1", "text": "2 + 2 = 4."}],
    )
    prompt = build_evaluation_prompt(data)
    assert "What is two plus two?" in prompt
    assert "Four." in prompt
    assert "E1" in prompt
    assert "Do not score relevance" in prompt


def test_source_document_gets_traceable_user_source_id():
    data = AccuracyJudgeInput(
        question="What is two plus two?",
        ai_response="Four.",
        source_document="Two plus two equals four.",
    )
    assert data.effective_evidence()[0].evidence_id == "USER_SOURCE"


def test_no_reference_returns_insufficient_without_calling_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "test-model")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Gemini must not be called without reference material")

    monkeypatch.setattr("backend.agents.accuracy_judge.call_gemini", fail_if_called)
    result = evaluate_accuracy({
        "question": "What is Python?",
        "ai_response": "Python is a programming language.",
    })
    assert result.score is None
    assert result.evaluation_status == AccuracyEvaluationStatus.INSUFFICIENT_EVIDENCE
    assert "not evidence" in result.reasoning


def test_parse_valid_json_and_code_fence():
    raw = '```json\n{"score": 9}\n```'
    assert parse_json_response(raw) == {"score": 9}


def test_parse_invalid_json_raises():
    with pytest.raises(RuntimeError, match="invalid JSON"):
        parse_json_response("not json")


def test_claim_requires_explanation():
    with pytest.raises(ValidationError):
        AccuracyClaimAssessment(
            claim_id="C1",
            claim_text="The claim",
            classification="correct",
            reasoning="",
            evidence_ids=[],
        )
