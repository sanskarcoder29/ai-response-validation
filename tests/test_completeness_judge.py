import json

import pytest
from pydantic import ValidationError

from backend.agents import completeness_judge as judge


def _valid_result(**overrides):
    data = {
        "score": 8,
        "reasoning": "Most expected requirements are covered, with one minor gap.",
        "requirement_assessments": [
            {
                "requirement_id": "R1",
                "requirement": "Define RAG.",
                "status": "addressed",
                "reasoning": "The response defines the concept.",
                "evidence_ids": ["E1"],
            },
            {
                "requirement_id": "R2",
                "requirement": "Explain how retrieval supplies context.",
                "status": "partially_addressed",
                "reasoning": "Retrieval is mentioned but not explained.",
                "evidence_ids": ["E1"],
            },
            {
                "requirement_id": "R3",
                "requirement": "Give two benefits.",
                "status": "missing",
                "reasoning": "No benefits are described.",
                "evidence_ids": [],
            },
        ],
        "supporting_evidence": ["E1"],
        "issues": ["Two benefits are missing."],
        "evaluation_status": "completed",
    }
    data.update(overrides)
    return data


def test_input_normalizes_optional_reference_answer():
    model = judge.CompletenessJudgeInput(
        question="  Explain RAG. ",
        ai_response="  RAG retrieves information. ",
        reference_answer="  Expected explanation.  ",
    )
    assert model.question == "Explain RAG."
    assert model.ai_response == "RAG retrieves information."
    assert model.reference_answer == "Expected explanation."


def test_evaluation_derives_aspect_lists_from_assessments():
    result = judge.CompletenessEvaluation.model_validate(_valid_result())
    assert result.addressed_aspects == ["Define RAG."]
    assert result.partially_addressed_aspects == [
        "Explain how retrieval supplies context."
    ]
    assert result.missing_aspects == ["Give two benefits."]


def test_duplicate_requirement_ids_are_rejected():
    data = _valid_result()
    data["requirement_assessments"].append(
        dict(data["requirement_assessments"][0])
    )
    with pytest.raises(ValidationError, match="Requirement IDs must be unique"):
        judge.CompletenessEvaluation.model_validate(data)


def test_insufficient_evidence_requires_null_score():
    data = _valid_result(
        score=None,
        requirement_assessments=[],
        supporting_evidence=[],
        issues=["No reference answer or source evidence was available."],
        evaluation_status="insufficient_evidence",
    )
    result = judge.CompletenessEvaluation.model_validate(data)
    assert result.score is None
    assert result.evaluation_status == judge.CompletenessEvaluationStatus.INSUFFICIENT_EVIDENCE


def test_insufficient_evidence_cannot_have_numeric_score():
    data = _valid_result(
        evaluation_status="insufficient_evidence",
        requirement_assessments=[],
        supporting_evidence=[],
    )
    with pytest.raises(ValidationError, match="null score"):
        judge.CompletenessEvaluation.model_validate(data)


def test_prompt_uses_reference_answer_when_available():
    model = judge.CompletenessJudgeInput(
        question="Explain RAG.",
        ai_response="RAG retrieves documents.",
        reference_answer="RAG combines retrieval with generation.",
        supporting_evidence=[{"evidence_id": "E1", "text": "Retrieved context."}],
    )
    prompt = judge.build_evaluation_prompt(model)
    assert "Use the reference answer as the primary coverage guide" in prompt
    assert "RAG combines retrieval with generation" in prompt
    assert '"evidence_id": "E1"' in prompt


def test_prompt_uses_rag_when_reference_is_unavailable():
    model = judge.CompletenessJudgeInput(
        question="Explain RAG.",
        ai_response="RAG retrieves documents.",
        supporting_evidence=[{"evidence_id": "E2", "text": "RAG combines retrieval and generation."}],
    )
    prompt = judge.build_evaluation_prompt(model)
    assert "No reference answer is available" in prompt
    assert "RAG combines retrieval and generation" in prompt


def test_prompt_does_not_invent_grounding_when_no_evidence_exists():
    model = judge.CompletenessJudgeInput(
        question="Explain two causes of climate change.",
        ai_response="Greenhouse gases contribute.",
    )
    prompt = judge.build_evaluation_prompt(model)
    assert "No reference answer or source chunks are available" in prompt
    assert "return insufficient_evidence" in prompt


def test_evaluate_completeness_parses_mocked_gemini_response(monkeypatch):
    expected = _valid_result()

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {
                "candidates": [{
                    "content": {"parts": [{"text": json.dumps(expected)}]}
                }]
            }

    monkeypatch.setattr(judge, "load_api_key", lambda: "test-key")
    monkeypatch.setattr(judge, "get_model_name", lambda: "test-model")
    monkeypatch.setattr(judge, "post_with_retries", lambda *args, **kwargs: FakeResponse())

    result = judge.evaluate_completeness({
        "question": "Explain RAG.",
        "ai_response": "RAG retrieves information.",
        "reference_answer": "RAG combines retrieval and generation.",
        "supporting_evidence": [{"evidence_id": "E1", "text": "Reference passage."}],
    })
    assert result.score == 8
    assert result.model == "test-model"
    assert result.addressed_aspects == ["Define RAG."]


def test_unknown_evidence_ids_are_rejected(monkeypatch):
    expected = _valid_result()
    expected["supporting_evidence"] = ["NOT-SUPPLIED"]
    expected["requirement_assessments"][0]["evidence_ids"] = ["NOT-SUPPLIED"]
    expected["requirement_assessments"][1]["evidence_ids"] = ["NOT-SUPPLIED"]

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(expected)}]}}]}

    monkeypatch.setattr(judge, "load_api_key", lambda: "test-key")
    monkeypatch.setattr(judge, "get_model_name", lambda: "test-model")
    monkeypatch.setattr(judge, "post_with_retries", lambda *args, **kwargs: FakeResponse())

    with pytest.raises(RuntimeError, match="not supplied"):
        judge.evaluate_completeness({
            "question": "Explain RAG.",
            "ai_response": "RAG retrieves information.",
            "supporting_evidence": [{"evidence_id": "E1", "text": "Evidence."}],
        })


def test_fully_complete_response_classification_scores_high():
    data = {
        "score": 10,
        "reasoning": "Every requested aspect is sufficiently addressed.",
        "requirement_assessments": [
            {"requirement_id": "R1", "requirement": "Define the concept.", "status": "addressed", "reasoning": "A clear definition is given."},
            {"requirement_id": "R2", "requirement": "Explain how it works.", "status": "addressed", "reasoning": "The process is explained."},
        ],
        "evaluation_status": "completed",
    }
    result = judge.CompletenessEvaluation.model_validate(data)
    assert result.score == 10
    assert len(result.addressed_aspects) == 2
    assert result.partially_addressed_aspects == []
    assert result.missing_aspects == []


def test_partially_complete_response_reports_partial_and_missing_aspects():
    data = {
        "score": 6,
        "reasoning": "The definition is covered but the requested explanation is incomplete.",
        "requirement_assessments": [
            {"requirement_id": "R1", "requirement": "Define the concept.", "status": "addressed", "reasoning": "A definition is provided."},
            {"requirement_id": "R2", "requirement": "Explain the process.", "status": "partially_addressed", "reasoning": "Only the first step is described."},
            {"requirement_id": "R3", "requirement": "Give two advantages.", "status": "missing", "reasoning": "No advantages are listed."},
        ],
        "evaluation_status": "completed",
    }
    result = judge.CompletenessEvaluation.model_validate(data)
    assert result.score == 6
    assert result.addressed_aspects == ["Define the concept."]
    assert result.partially_addressed_aspects == ["Explain the process."]
    assert result.missing_aspects == ["Give two advantages."]


def test_substantially_incomplete_response_reports_missing_requirements():
    data = {
        "score": 2,
        "reasoning": "The response does not cover most requested aspects.",
        "requirement_assessments": [
            {"requirement_id": "R1", "requirement": "Explain cause one.", "status": "missing", "reasoning": "Cause one is not discussed."},
            {"requirement_id": "R2", "requirement": "Explain cause two.", "status": "missing", "reasoning": "Cause two is not discussed."},
            {"requirement_id": "R3", "requirement": "Describe one consequence.", "status": "partially_addressed", "reasoning": "A consequence is mentioned without explanation."},
        ],
        "evaluation_status": "completed",
    }
    result = judge.CompletenessEvaluation.model_validate(data)
    assert result.score == 2
    assert len(result.missing_aspects) == 2
    assert len(result.partially_addressed_aspects) == 1
