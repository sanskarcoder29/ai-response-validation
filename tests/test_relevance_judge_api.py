
import json

import pytest

from backend.agents import relevance_judge


class FakeResponse:
    """A simulated HTTP response. No real network request is made."""

    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = ""

    def json(self):
        return self._payload


def make_gemini_response(evaluation):
    """Build a simulated Gemini response containing evaluation JSON."""

    generated_text = json.dumps(evaluation)

    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": generated_text,
                        }
                    ]
                },
                "finishReason": "STOP",
            }
        ]
    }


def test_complete_relevance_evaluation_with_mocked_gemini(
    monkeypatch,
):
    """Test the complete evaluation flow without calling Gemini."""

    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv(
        "GEMINI_JUDGE_MODEL",
        "gemini-3.8-flash",
    )

    simulated_evaluation = {
        "score": 9,
        "category": "fully_relevant",
        "reasoning": (
            "The response directly and clearly answers the question."
        ),
        "strengths": [
            "Addresses the main question.",
            "Provides relevant information.",
        ],
        "issues": [
            "One minor detail could be explained further."
        ],
    }

    simulated_response = FakeResponse(
        200,
        make_gemini_response(simulated_evaluation),
    )

    captured_requests = []

    def fake_post(url, headers, json, timeout):
        captured_requests.append(
            {
                "url": url,
                "headers": headers,
                "payload": json,
                "timeout": timeout,
            }
        )

        return simulated_response

    monkeypatch.setattr(
        relevance_judge.requests,
        "post",
        fake_post,
    )

    result = relevance_judge.evaluate_relevance(
        {
            "question": "What is artificial intelligence?",
            "ai_response": (
                "Artificial intelligence enables machines "
                "to perform tasks that normally require human intelligence."
            ),
        }
    )

    # Verify the evaluation output.
    assert result.score == 9
    assert result.category.value == "fully_relevant"
    assert result.rubric_version == "m2.1-v1"
    assert result.model == "gemini-3.8-flash"

    # Verify that exactly one simulated API request was made.
    assert len(captured_requests) == 1

    request = captured_requests[0]

    # Verify the request URL and authentication header.
    assert request["url"].endswith(
        "/models/gemini-3.8-flash:generateContent"
    )

    assert (
        request["headers"]["x-goog-api-key"]
        == "test-api-key"
    )

    # Verify Gemini structured output configuration.
    generation_config = request["payload"]["generationConfig"]

    assert (
        generation_config["responseMimeType"]
        == "application/json"
    )

    schema = generation_config["responseJsonSchema"]

    assert schema["type"] == "object"
    assert schema["properties"]["score"]["type"] == "integer"
    assert schema["properties"]["category"]["type"] == "string"

    # The API key must not appear in the returned evaluation.
    assert "test-api-key" not in result.model_dump_json()


def test_gemini_quota_error_is_handled(monkeypatch):
    """Verify that HTTP 429 produces a clear quota error."""

    simulated_response = FakeResponse(
        429,
        {
            "error": {
                "message": "Quota exceeded."
            }
        },
    )

    def fake_post(*args, **kwargs):
        return simulated_response

    monkeypatch.setattr(
        relevance_judge.requests,
        "post",
        fake_post,
    )

    with pytest.raises(
        RuntimeError,
        match="quota or rate limit",
    ):
        relevance_judge.call_gemini(
            prompt="Test prompt",
            api_key="test-api-key",
            model_name="gemini-3.8-flash",
        )


def test_invalid_gemini_category_is_rejected(monkeypatch):
    """Verify that an invalid score/category combination is rejected."""

    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv(
        "GEMINI_JUDGE_MODEL",
        "gemini-3.8-flash",
    )

    invalid_evaluation = {
        "score": 10,
        "category": "off_topic",
        "reasoning": "This is a deliberately mismatched evaluation.",
        "strengths": [],
        "issues": [],
    }

    simulated_response = FakeResponse(
        200,
        make_gemini_response(invalid_evaluation),
    )

    def fake_post(*args, **kwargs):
        return simulated_response

    monkeypatch.setattr(
        relevance_judge.requests,
        "post",
        fake_post,
    )

    with pytest.raises(
        RuntimeError,
        match="failed validation",
    ):
        relevance_judge.evaluate_relevance(
            {
                "question": "What is Python?",
                "ai_response": "Python is a programming language.",
            }
        )
