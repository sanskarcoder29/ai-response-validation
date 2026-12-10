from frontend.batch_utils import parse_batch_csv


def test_parse_rejects_unterminated_quoted_csv_field():
    content = (
        "question,ai_response\n"
        '\"Explain photosynthesis\",\"This response has an opening quote but no closing quote\n'
    )
    parsed = parse_batch_csv(content)
    assert parsed["error"] is not None
    assert parsed["error"].startswith("Could not parse CSV:")
    assert parsed["rows"] == []


def test_parse_still_accepts_valid_quoted_csv_fields():
    content = (
        "question,ai_response\n"
        '\"What is photosynthesis?\",\"Plants use sunlight, water, and carbon dioxide.\"\n'
    )
    parsed = parse_batch_csv(content)
    assert parsed["error"] is None
    assert parsed["valid_rows"] == 1
    assert parsed["rows"][0]["payload"]["ai_response"] == "Plants use sunlight, water, and carbon dioxide."
