import json

import pytest

from backend.agents import accuracy_judge


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = ""

    def json(self):
        return self._payload


def make_gemini_response(evaluation):
    return {
        "candidates": [{
            "content": {"parts": [{"text": json.dumps(evaluation)}]},
            "finishReason": "STOP",
        }]
    }


def test_complete_accuracy_flow_with_mocked_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "gemini-3.8-flash")

    evaluation = {
        "score": 10,
        "reasoning": "The only factual claim agrees with the reference answer and evidence.",
        "claim_assessments": [{
            "claim_id": "C1",
            "claim_text": "Two plus two equals four.",
            "classification": "correct",
            "reasoning": "The supplied evidence explicitly supports this arithmetic result.",
            "evidence_ids": ["E1"],
        }],
        "supporting_evidence": ["E1"],
        "issues": [],
        "evaluation_status": "completed",
        "evidence_coverage": 1.0,
    }
    simulated_response = FakeResponse(200, make_gemini_response(evaluation))
    captured = []

    def fake_post(url, headers, json, timeout):
        captured.append({"url": url, "headers": headers, "payload": json, "timeout": timeout})
        return simulated_response

    monkeypatch.setattr(accuracy_judge.requests, "post", fake_post)
    result = accuracy_judge.evaluate_accuracy({
        "question": "What is two plus two?",
        "ai_response": "Two plus two equals four.",
        "reference_answer": "Four.",
        "supporting_evidence": [{"evidence_id": "E1", "text": "2 + 2 = 4."}],
    })

    assert result.score == 10
    assert result.claim_assessments[0].classification.value == "correct"
    assert result.supporting_evidence == ["E1"]
    assert result.model == "gemini-3.8-flash"
    assert len(captured) == 1
    assert captured[0]["headers"]["x-goog-api-key"] == "test-api-key"
    assert captured[0]["payload"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "test-api-key" not in result.model_dump_json()


def test_unknown_evidence_id_is_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "test-model")
    evaluation = {
        "score": 8,
        "reasoning": "Assessment based on evidence.",
        "claim_assessments": [{
            "claim_id": "C1",
            "claim_text": "A factual statement.",
            "classification": "correct",
            "reasoning": "The claim is supported.",
            "evidence_ids": ["E999"],
        }],
        "supporting_evidence": ["E999"],
        "issues": [],
        "evaluation_status": "completed",
        "evidence_coverage": 1.0,
    }
    monkeypatch.setattr(
        accuracy_judge,
        "call_gemini",
        lambda **kwargs: make_gemini_response(evaluation),
    )
    with pytest.raises(RuntimeError, match="not supplied"):
        accuracy_judge.evaluate_accuracy({
            "question": "What is two plus two?",
            "ai_response": "Two plus two equals four.",
            "supporting_evidence": [{"evidence_id": "E1", "text": "2 + 2 = 4."}],
        })


def test_invalid_score_status_combination_is_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "test-model")
    evaluation = {
        "score": 0,
        "reasoning": "No evidence was available.",
        "claim_assessments": [],
        "supporting_evidence": [],
        "issues": ["No usable evidence."],
        "evaluation_status": "insufficient_evidence",
        "evidence_coverage": 0.0,
    }
    monkeypatch.setattr(
        accuracy_judge,
        "call_gemini",
        lambda **kwargs: make_gemini_response(evaluation),
    )
    with pytest.raises(RuntimeError, match="failed validation"):
        accuracy_judge.evaluate_accuracy({
            "question": "What is Python?",
            "ai_response": "Python is a language.",
            "reference_answer": "A programming language.",
        })


def test_gemini_quota_error_is_handled():
    response = FakeResponse(429, {"error": {"message": "Quota exceeded."}})
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(accuracy_judge.requests, "post", lambda *a, **k: response)
    try:
        with pytest.raises(RuntimeError, match="quota or rate limit"):
            accuracy_judge.call_gemini("prompt", "key", "test-model")
    finally:
        monkeypatch.undo()
