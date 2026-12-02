import json

import pytest

from backend.agents import hallucination_judge


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = ""

    def json(self):
        return self._payload


def make_gemini_response(evaluation):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(evaluation)}]}, "finishReason": "STOP"}]}


def good_evaluation():
    claim = {
        "claim_id": "C1",
        "claim_text": "Water has the formula H2O.",
        "classification": "supported",
        "reasoning": "Evidence E1 explicitly states the formula.",
        "evidence_ids": ["E1"],
        "finding_types": [],
    }
    return {
        "score": 10,
        "reasoning": "The factual claim is directly supported by E1.",
        "claim_assessments": [claim],
        "hallucination_flags": [],
        "supporting_evidence": ["E1"],
        "issues": [],
        "evaluation_status": "completed",
        "evidence_coverage": 1.0,
    }


def test_complete_hallucination_evaluation_with_mocked_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "gemini-3.8-flash")
    captured = []

    def fake_post(url, headers, json, timeout):
        captured.append({"url": url, "headers": headers, "payload": json, "timeout": timeout})
        return FakeResponse(200, make_gemini_response(good_evaluation()))

    monkeypatch.setattr(hallucination_judge.requests, "post", fake_post)
    result = hallucination_judge.evaluate_hallucinations({
        "question": "What is the chemical formula of water?",
        "ai_response": "Water has the formula H2O.",
        "supporting_evidence": [{"evidence_id": "E1", "text": "A water molecule has two hydrogen atoms and one oxygen atom."}],
    })
    assert result.score == 10
    assert result.claim_assessments[0].classification.value == "supported"
    assert result.rubric_version == "m2.1-v1"
    assert result.model == "gemini-3.8-flash"
    assert len(captured) == 1
    assert captured[0]["url"].endswith("/models/gemini-3.8-flash:generateContent")
    assert captured[0]["headers"]["x-goog-api-key"] == "test-api-key"
    assert captured[0]["payload"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "test-api-key" not in result.model_dump_json()


def test_no_evidence_returns_insufficient_without_api_call(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    def fail_post(*args, **kwargs):
        raise AssertionError("No API call should be made without evidence.")
    monkeypatch.setattr(hallucination_judge.requests, "post", fail_post)
    result = hallucination_judge.evaluate_hallucinations({
        "question": "What is Python?", "ai_response": "Python is a language."
    })
    assert result.score is None
    assert result.evaluation_status.value == "insufficient_evidence"


def test_reference_answer_is_used_as_candidate_evidence(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    captured = []
    def fake_post(url, headers, json, timeout):
        captured.append(json["contents"][0]["parts"][0]["text"])
        evaluation = good_evaluation()
        evaluation["claim_assessments"][0]["evidence_ids"] = ["REFERENCE_ANSWER"]
        evaluation["supporting_evidence"] = ["REFERENCE_ANSWER"]
        return FakeResponse(200, make_gemini_response(evaluation))
    monkeypatch.setattr(hallucination_judge.requests, "post", fake_post)
    hallucination_judge.evaluate_hallucinations({
        "question": "What is water?", "ai_response": "Water is H2O.",
        "reference_answer": "Water is H2O.",
    })
    assert "REFERENCE_ANSWER" in captured[0]


def test_unknown_evidence_id_is_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    evaluation = good_evaluation()
    evaluation["supporting_evidence"] = ["E999"]
    def fake_post(*args, **kwargs):
        return FakeResponse(200, make_gemini_response(evaluation))
    monkeypatch.setattr(hallucination_judge.requests, "post", fake_post)
    with pytest.raises(RuntimeError, match="not supplied"):
        hallucination_judge.evaluate_hallucinations({
            "question": "What is water?", "ai_response": "Water is H2O.",
            "supporting_evidence": [{"evidence_id": "E1", "text": "Water is H2O."}],
        })


def test_contradicted_claim_requires_matching_flag_and_evidence(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    evaluation = {
        "score": 0,
        "reasoning": "The claim directly conflicts with the evidence.",
        "claim_assessments": [{
            "claim_id": "C1", "claim_text": "Two plus two equals five.",
            "classification": "contradicted", "reasoning": "E1 says the result is four.",
            "evidence_ids": ["E1"], "finding_types": ["contradicted"],
        }],
        "hallucination_flags": [{
            "claim_id": "C1", "finding_type": "contradicted",
            "reasoning": "The claim conflicts with E1.", "evidence_ids": ["E1"],
        }],
        "supporting_evidence": ["E1"], "issues": ["C1 is contradicted."],
        "evaluation_status": "completed", "evidence_coverage": 1.0,
    }
    def fake_post(*args, **kwargs):
        return FakeResponse(200, make_gemini_response(evaluation))
    monkeypatch.setattr(hallucination_judge.requests, "post", fake_post)
    result = hallucination_judge.evaluate_hallucinations({
        "question": "What is two plus two?", "ai_response": "Two plus two equals five.",
        "supporting_evidence": [{"evidence_id": "E1", "text": "Two plus two equals four."}],
    })
    assert result.score == 0
    assert result.hallucination_flags[0].finding_type.value == "contradicted"


def test_quota_error_is_handled(monkeypatch):
    def fake_post(*args, **kwargs):
        return FakeResponse(429, {"error": {"message": "Quota exceeded."}})
    monkeypatch.setattr(hallucination_judge.requests, "post", fake_post)
    with pytest.raises(RuntimeError, match="quota or rate limit"):
        hallucination_judge.call_gemini("prompt", "test-api-key", "gemini-3.8-flash")


def test_invalid_classification_is_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    evaluation = good_evaluation()
    evaluation["claim_assessments"][0]["classification"] = "probably_true"
    def fake_post(*args, **kwargs):
        return FakeResponse(200, make_gemini_response(evaluation))
    monkeypatch.setattr(hallucination_judge.requests, "post", fake_post)
    with pytest.raises(RuntimeError, match="failed validation"):
        hallucination_judge.evaluate_hallucinations({
            "question": "What is water?", "ai_response": "Water is H2O.",
            "supporting_evidence": [{"evidence_id": "E1", "text": "Water is H2O."}],
        })
