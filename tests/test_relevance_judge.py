
import pytest
from pydantic import ValidationError

from backend.agents.relevance_judge import (
    RelevanceCategory,
    RelevanceEvaluation,
    RelevanceJudgeInput,
    build_evaluation_prompt,
    build_response_schema,
    category_for_score,
    extract_response_text,
    parse_json_response,
)


@pytest.mark.parametrize(
    ("score", "expected_category"),
    [
        (0, RelevanceCategory.OFF_TOPIC),
        (1, RelevanceCategory.OFF_TOPIC),
        (2, RelevanceCategory.MOSTLY_UNRELATED),
        (3, RelevanceCategory.MOSTLY_UNRELATED),
        (4, RelevanceCategory.PARTIALLY_RELEVANT),
        (5, RelevanceCategory.PARTIALLY_RELEVANT),
        (6, RelevanceCategory.PARTIALLY_RELEVANT),
        (7, RelevanceCategory.MOSTLY_RELEVANT),
        (8, RelevanceCategory.MOSTLY_RELEVANT),
        (9, RelevanceCategory.FULLY_RELEVANT),
        (10, RelevanceCategory.FULLY_RELEVANT),
    ],
)
def test_category_for_score(score, expected_category):
    assert category_for_score(score) == expected_category


@pytest.mark.parametrize("score", [-1, 11])
def test_category_for_score_rejects_out_of_range(score):
    with pytest.raises(ValueError):
        category_for_score(score)


def test_category_for_score_rejects_non_integer():
    with pytest.raises(TypeError):
        category_for_score(5.5)


def test_category_for_score_rejects_boolean():
    with pytest.raises(TypeError):
        category_for_score(True)


def test_input_validation_and_whitespace_cleanup():
    data = RelevanceJudgeInput(
        question="  What is artificial intelligence?  ",
        ai_response="  Artificial intelligence enables machines to perform tasks.  ",
    )

    assert data.question == "What is artificial intelligence?"
    assert data.ai_response == (
        "Artificial intelligence enables machines to perform tasks."
    )


def test_input_rejects_blank_question():
    with pytest.raises(ValidationError):
        RelevanceJudgeInput(
            question="   ",
            ai_response="A valid response.",
        )


def test_input_rejects_blank_response():
    with pytest.raises(ValidationError):
        RelevanceJudgeInput(
            question="What is AI?",
            ai_response="   ",
        )


def test_valid_relevance_evaluation():
    result = RelevanceEvaluation(
        score=10,
        category=RelevanceCategory.FULLY_RELEVANT,
        reasoning="The response directly answers the question.",
        strengths=["Directly answers the question."],
        issues=[],
    )

    assert result.score == 10
    assert result.category == RelevanceCategory.FULLY_RELEVANT
    assert result.rubric_version == "m2.1-v1"


def test_evaluation_rejects_mismatched_category():
    with pytest.raises(ValidationError):
        RelevanceEvaluation(
            score=10,
            category=RelevanceCategory.OFF_TOPIC,
            reasoning="The response is relevant.",
            strengths=["Direct answer."],
            issues=[],
        )


def test_evaluation_rejects_score_above_ten():
    with pytest.raises(ValidationError):
        RelevanceEvaluation(
            score=11,
            category=RelevanceCategory.FULLY_RELEVANT,
            reasoning="Test reasoning.",
            strengths=[],
            issues=[],
        )


def test_response_schema_uses_lowercase_json_types():
    schema = build_response_schema()

    assert schema["type"] == "object"
    assert schema["properties"]["score"]["type"] == "integer"
    assert schema["properties"]["category"]["type"] == "string"
    assert schema["properties"]["strengths"]["type"] == "array"
    assert schema["properties"]["issues"]["type"] == "array"


def test_prompt_contains_question_and_response():
    data = RelevanceJudgeInput(
        question="What is machine learning?",
        ai_response="Machine learning is a branch of AI.",
    )

    prompt = build_evaluation_prompt(data)

    assert "What is machine learning?" in prompt
    assert "Machine learning is a branch of AI." in prompt
    assert "0 to 10" in prompt


def test_parse_valid_json_response():
    generated_text = """
    {
        "score": 9,
        "category": "fully_relevant",
        "reasoning": "The answer directly addresses the question.",
        "strengths": ["Clear and relevant explanation."],
        "issues": []
    }
    """

    result = parse_json_response(generated_text)

    assert result["score"] == 9
    assert result["category"] == "fully_relevant"


def test_parse_json_with_markdown_code_fence():
    generated_text = """```json
    {
        "score": 8,
        "category": "mostly_relevant",
        "reasoning": "The main question is answered.",
        "strengths": ["Addresses the main topic."],
        "issues": ["A minor detail is missing."]
    }
    ```"""

    result = parse_json_response(generated_text)

    assert result["score"] == 8
    assert result["category"] == "mostly_relevant"


def test_parse_invalid_json_rejects_response():
    with pytest.raises(RuntimeError):
        parse_json_response("This is not valid JSON.")


def test_extract_gemini_response_text():
    response_data = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": '{"score": 9,'},
                        {"text": '"category": "fully_relevant}'} ,
                    ]
                },
                "finishReason": "STOP",
            }
        ]
    }

    result = extract_response_text(response_data)

    assert result == (
        '{"score": 9,"category": "fully_relevant}'
    )


def test_extract_text_rejects_empty_response():
    with pytest.raises(RuntimeError):
        extract_response_text({"candidates": []})
