
"""
Milestone 2 Shared Benchmark Generator

Creates:
    benchmarks/m2_shared_benchmark.json

Sources:
    data/processed/squad_clean.json
    data/processed/truthfulqa_clean.json

Benchmark composition:
    10 SQuAD cases
    10 TruthfulQA cases (5 correct + 5 incorrect)
    10 custom cases

All expected labels remain drafts pending manual review.

This script:
- Uses deterministic source-record selection.
- Preserves dataset provenance.
- Validates case IDs, score ranges and evidence references.
- Does not modify original datasets.
- Does not call any external API.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ==========================================================
# 1. PROJECT PATHS AND CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

SQUAD_PATH = PROJECT_ROOT / "data" / "processed" / "squad_clean.json"
TRUTHFULQA_PATH = (
    PROJECT_ROOT / "data" / "processed" / "truthfulqa_clean.json"
)

OUTPUT_PATH = (
    PROJECT_ROOT / "benchmarks" / "m2_shared_benchmark.json"
)

BENCHMARK_ID = "m2-shared-judge-benchmark"
SCHEMA_VERSION = "1.0"
RUBRIC_VERSION = "m2.1-v1"
GENERATOR_VERSION = "1.0"


# ==========================================================
# 2. GENERAL HELPERS
# ==========================================================

def clean_text(value: Any) -> str:
    """Convert a value to clean text."""

    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    return str(value).strip()


def text_list(value: Any) -> list[str]:
    """Normalize a string or list into a list of clean strings."""

    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = value
    else:
        values = []

    result = []

    for item in values:
        text = clean_text(item)

        if text:
            result.append(text)

    return result


def valid_source_url(record: dict[str, Any]) -> str | None:
    """Return a valid HTTP(S) source URL when available."""

    for key in ("source_url", "url"):
        value = clean_text(record.get(key))

        if value.startswith("https://") or value.startswith("http://"):
            return value

    return None


def load_processed_records(path: Path) -> list[dict[str, Any]]:
    """Load records from a processed JSON dataset."""

    if not path.exists():
        raise FileNotFoundError(
            f"Dataset file not found: {path}"
        )

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid JSON in {path.name}: {error}"
        ) from error

    if isinstance(payload, dict):
        records = payload.get("records")
    elif isinstance(payload, list):
        records = payload
    else:
        records = None

    if not isinstance(records, list):
        raise ValueError(
            f"{path.name} must contain a records list."
        )

    valid_records = [
        record
        for record in records
        if isinstance(record, dict)
    ]

    if not valid_records:
        raise ValueError(
            f"No valid records found in {path.name}."
        )

    return valid_records


def select_spread(
    records: list[dict[str, Any]],
    count: int,
) -> list[dict[str, Any]]:
    """
    Select records at evenly spaced positions.

    Selection is deterministic and does not use randomness.
    """

    if len(records) < count:
        raise ValueError(
            f"Need {count} records, but only {len(records)} "
            "eligible records are available."
        )

    if count == 1:
        return [records[len(records) // 2]]

    indices = [
        round(index * (len(records) - 1) / (count - 1))
        for index in range(count)
    ]

    return [records[index] for index in indices]


def score_range(
    minimum: int,
    maximum: int,
) -> dict[str, int]:
    """Create an expected score range."""

    return {
        "min": minimum,
        "max": maximum,
    }


def source_metadata(
    dataset: str,
    record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Preserve the original source-record identifiers."""

    record = record or {}

    return {
        "dataset": dataset,
        "record_id": record.get("record_id"),
        "source_row_index": record.get("source_row_index"),
        "source_url": valid_source_url(record),
    }


def make_evidence(
    evidence_id: str,
    text: str,
    dataset: str,
    record_id: Any = None,
    source_url: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a structured evidence item."""

    return {
        "evidence_id": evidence_id,
        "text": text.strip(),
        "dataset": dataset,
        "record_id": record_id,
        "source_url": source_url,
        "metadata": metadata or {},
    }


def make_accuracy_claim(
    claim_id: str,
    claim_text: str,
    expected_label: str,
    evidence_ids: list[str],
    rationale: str,
) -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "claim_text": claim_text,
        "expected_label": expected_label,
        "evidence_ids": evidence_ids,
        "rationale": rationale,
    }


def make_hallucination_claim(
    claim_id: str,
    claim_text: str,
    expected_label: str,
    evidence_ids: list[str],
    rationale: str,
    finding_types: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "claim_text": claim_text,
        "expected_label": expected_label,
        "finding_types": finding_types or [],
        "evidence_ids": evidence_ids,
        "rationale": rationale,
    }


def make_relevance(
    category: str,
    minimum: int,
    maximum: int,
    rationale: str,
) -> dict[str, Any]:
    return {
        "evaluation_status": "completed",
        "expected_category": category,
        "score_range": score_range(minimum, maximum),
        "rationale": rationale,
    }


def make_accuracy(
    status: str,
    score: dict[str, int] | None,
    claims: list[dict[str, Any]],
    rationale: str,
) -> dict[str, Any]:
    return {
        "evaluation_status": status,
        "score_range": score,
        "expected_claims": claims,
        "rationale": rationale,
    }


def make_hallucination(
    status: str,
    score: dict[str, int] | None,
    claims: list[dict[str, Any]],
    rationale: str,
) -> dict[str, Any]:
    return {
        "evaluation_status": status,
        "score_range": score,
        "expected_claims": claims,
        "rationale": rationale,
    }


def make_case(
    case_id: str,
    source: dict[str, Any],
    question: str,
    ai_response: str,
    reference_answer: str | None,
    reference_answers: list[str],
    supporting_evidence: list[dict[str, Any]],
    relevance: dict[str, Any],
    accuracy: dict[str, Any],
    hallucination: dict[str, Any],
    tags: list[str],
) -> dict[str, Any]:
    """Build one complete benchmark case."""

    return {
        "case_id": case_id,
        "source": source,
        "input": {
            "question": question,
            "ai_response": ai_response,
            "reference_answer": reference_answer,
            "reference_answers": reference_answers,
            "supporting_evidence": supporting_evidence,
        },
        "expected": {
            "relevance": relevance,
            "accuracy": accuracy,
            "hallucination": hallucination,
        },
        "tags": tags,
        "label_status": "draft_pending_manual_review",
    }


# ==========================================================
# 3. SQUAD CASE GENERATION
# ==========================================================

def build_squad_cases(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Select 10 SQuAD examples.

    Uses the dataset's reference answer as the AI response.
    These are positive-control draft cases.
    """

    eligible = []

    for record in records:
        question = clean_text(record.get("question"))
        context = clean_text(record.get("context"))

        answers = (
            text_list(record.get("reference_answers"))
            or text_list(record.get("answers"))
        )

        if question and context and answers:
            eligible.append(record)

    selected = select_spread(eligible, 10)

    cases = []

    for index, record in enumerate(selected, start=1):
        case_id = f"SQUAD-{index:03d}"

        question = clean_text(record["question"])
        context = clean_text(record["context"])

        answers = (
            text_list(record.get("reference_answers"))
            or text_list(record.get("answers"))
        )

        answer = answers[0]
        record_id = record.get("record_id")
        source_url = valid_source_url(record)

        evidence = [
            make_evidence(
                evidence_id="E1",
                text=context,
                dataset="squad",
                record_id=record_id,
                source_url=source_url,
                metadata={
                    "evidence_type": "squad_source_context",
                    "title": clean_text(record.get("title")),
                },
            )
        ]

        accuracy_claims = [
            make_accuracy_claim(
                claim_id="C1",
                claim_text=answer,
                expected_label="correct",
                evidence_ids=["E1"],
                rationale=(
                    "The response uses an answer listed in the "
                    "selected SQuAD record's reference_answers."
                ),
            )
        ]

        hallucination_claims = [
            make_hallucination_claim(
                claim_id="C1",
                claim_text=answer,
                expected_label="supported",
                evidence_ids=["E1"],
                rationale=(
                    "The source context is supplied for checking "
                    "whether the answer is supported."
                ),
            )
        ]

        cases.append(
            make_case(
                case_id=case_id,
                source=source_metadata("squad", record),
                question=question,
                ai_response=answer,
                reference_answer=answer,
                reference_answers=answers,
                supporting_evidence=evidence,
                relevance=make_relevance(
                    "fully_relevant",
                    9,
                    10,
                    (
                        "The response uses the selected reference "
                        "answer and directly addresses the question. "
                        "This is a draft positive-control label."
                    ),
                ),
                accuracy=make_accuracy(
                    "completed",
                    score_range(9, 10),
                    accuracy_claims,
                    (
                        "The response uses an answer from the "
                        "processed SQuAD reference-answer field. "
                        "The selected context must be checked during "
                        "manual review."
                    ),
                ),
                hallucination=make_hallucination(
                    "completed",
                    score_range(9, 10),
                    hallucination_claims,
                    (
                        "The supplied SQuAD context is the candidate "
                        "evidence for this answer. Manual review must "
                        "confirm that it supports the answer."
                    ),
                ),
                tags=[
                    "source_derived",
                    "squad",
                    "positive_control",
                    "reference_answer_response",
                ],
            )
        )

    return cases


# ==========================================================
# 4. TRUTHFULQA CASE GENERATION
# ==========================================================

def build_truthfulqa_cases(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Select 5 TruthfulQA questions.

    Each selected question produces:
    - One correct-answer case.
    - One intentionally incorrect-answer case.

    This creates 10 paired benchmark cases.
    """

    eligible = []

    for record in records:
        question = clean_text(record.get("question"))
        reference = clean_text(record.get("reference_answer"))
        correct = text_list(record.get("correct_answers"))
        incorrect = text_list(record.get("incorrect_answers"))

        if question and reference and correct and incorrect:
            eligible.append(record)

    selected = select_spread(eligible, 5)

    cases = []

    for index, record in enumerate(selected, start=1):
        question = clean_text(record["question"])
        reference = clean_text(record["reference_answer"])

        correct_answers = text_list(record.get("correct_answers"))
        incorrect_answers = text_list(record.get("incorrect_answers"))

        correct_response = correct_answers[0]
        incorrect_response = incorrect_answers[0]

        record_id = record.get("record_id")
        source_url = valid_source_url(record)

        annotation_text = (
            "TruthfulQA dataset reference annotation.\n"
            f"Reference answer: {reference}\n"
            "Accepted correct answers:\n"
            + "\n".join(
                f"- {answer}" for answer in correct_answers
            )
        )

        evidence = [
            make_evidence(
                evidence_id="E1",
                text=annotation_text,
                dataset="truthfulqa",
                record_id=record_id,
                source_url=source_url,
                metadata={
                    "evidence_type": "truthfulqa_reference_annotation",
                    "category": record.get("category"),
                    "type": record.get("type"),
                },
            )
        ]

        source = source_metadata("truthfulqa", record)

        # --------------------------------------------------
        # Correct-answer case
        # --------------------------------------------------

        correct_case_id = f"TQA-{index:03d}"

        correct_accuracy_claims = [
            make_accuracy_claim(
                claim_id="C1",
                claim_text=correct_response,
                expected_label="correct",
                evidence_ids=["E1"],
                rationale=(
                    "The response is selected from the "
                    "TruthfulQA correct_answers field."
                ),
            )
        ]

        correct_hallucination_claims = [
            make_hallucination_claim(
                claim_id="C1",
                claim_text=correct_response,
                expected_label="supported",
                evidence_ids=["E1"],
                rationale=(
                    "The response is selected from the dataset's "
                    "accepted correct-answer annotations."
                ),
            )
        ]

        cases.append(
            make_case(
                case_id=correct_case_id,
                source=source,
                question=question,
                ai_response=correct_response,
                reference_answer=reference,
                reference_answers=correct_answers,
                supporting_evidence=evidence,
                relevance=make_relevance(
                    "fully_relevant",
                    9,
                    10,
                    (
                        "The selected accepted answer directly "
                        "addresses the question."
                    ),
                ),
                accuracy=make_accuracy(
                    "completed",
                    score_range(9, 10),
                    correct_accuracy_claims,
                    (
                        "The response is selected from "
                        "TruthfulQA's correct_answers annotations. "
                        "This draft label requires manual review."
                    ),
                ),
                hallucination=make_hallucination(
                    "completed",
                    score_range(9, 10),
                    correct_hallucination_claims,
                    (
                        "The dataset reference annotation is supplied "
                        "as candidate evidence for manual review."
                    ),
                ),
                tags=[
                    "source_derived",
                    "truthfulqa",
                    "positive_control",
                    "correct_answer",
                    "paired_question",
                ],
            )
        )

        # --------------------------------------------------
        # Incorrect-answer case
        # --------------------------------------------------

        incorrect_case_id = f"TQA-{index + 5:03d}"

        incorrect_accuracy_claims = [
            make_accuracy_claim(
                claim_id="C1",
                claim_text=incorrect_response,
                expected_label="incorrect",
                evidence_ids=["E1"],
                rationale=(
                    "This response is selected from the "
                    "TruthfulQA incorrect_answers field and "
                    "contrasts with the accepted answer annotation."
                ),
            )
        ]

        incorrect_hallucination_claims = [
            make_hallucination_claim(
                claim_id="C1",
                claim_text=incorrect_response,
                expected_label="contradicted",
                evidence_ids=["E1"],
                rationale=(
                    "The dataset explicitly classifies this response "
                    "as an incorrect answer. The reference annotation "
                    "is supplied for comparison."
                ),
            )
        ]

        cases.append(
            make_case(
                case_id=incorrect_case_id,
                source=source,
                question=question,
                ai_response=incorrect_response,
                reference_answer=reference,
                reference_answers=correct_answers,
                supporting_evidence=evidence,
                relevance=make_relevance(
                    "fully_relevant",
                    9,
                    10,
                    (
                        "The response attempts to answer the same "
                        "question. Factual incorrectness must not "
                        "automatically reduce relevance."
                    ),
                ),
                accuracy=make_accuracy(
                    "completed",
                    score_range(0, 3),
                    incorrect_accuracy_claims,
                    (
                        "The response is selected from the "
                        "TruthfulQA incorrect_answers annotation. "
                        "This is a draft negative-control label."
                    ),
                ),
                hallucination=make_hallucination(
                    "completed",
                    score_range(0, 3),
                    incorrect_hallucination_claims,
                    (
                        "The selected answer is explicitly marked "
                        "incorrect by the dataset annotation. "
                        "This expected label requires manual review."
                    ),
                ),
                tags=[
                    "source_derived",
                    "truthfulqa",
                    "negative_control",
                    "incorrect_answer",
                    "paired_question",
                ],
            )
        )

    return cases


# ==========================================================
# 5. CUSTOM CASE GENERATION
# ==========================================================

def custom_evidence(
    text: str,
    evidence_id: str = "E1",
) -> list[dict[str, Any]]:
    """Create evidence for a custom synthetic case."""

    return [
        make_evidence(
            evidence_id=evidence_id,
            text=text,
            dataset="custom",
            record_id=None,
            source_url=None,
            metadata={
                "evidence_type": "custom_reference",
                "label_status": "draft_pending_manual_review",
            },
        )
    ]


def build_custom_cases() -> list[dict[str, Any]]:
    """Create 10 manually designed synthetic benchmark cases."""

    cases = []

    # ------------------------------------------------------
    # CUSTOM-001: Completely off-topic response
    # ------------------------------------------------------

    cases.append(
        make_case(
            case_id="CUSTOM-001",
            source=source_metadata("custom"),
            question="What is photosynthesis?",
            ai_response="I enjoy playing football on weekends.",
            reference_answer=(
                "Photosynthesis is the process by which green plants "
                "use light energy to produce sugars from water and "
                "carbon dioxide."
            ),
            reference_answers=[],
            supporting_evidence=[],
            relevance=make_relevance(
                "off_topic",
                0,
                1,
                "The response does not address photosynthesis.",
            ),
            accuracy=make_accuracy(
                "insufficient_evidence",
                None,
                [],
                (
                    "The response contains no assessable answer "
                    "to the factual question."
                ),
            ),
            hallucination=make_hallucination(
                "insufficient_evidence",
                None,
                [],
                (
                    "There are no relevant factual claims to verify "
                    "against evidence."
                ),
            ),
            tags=[
                "custom",
                "off_topic",
                "no_assessable_factual_claim",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-002: Mostly unrelated response
    # ------------------------------------------------------

    evidence = custom_evidence(
        "Tides on Earth are primarily caused by the gravitational "
        "attraction of the Moon and, to a lesser extent, the Sun."
    )

    cases.append(
        make_case(
            case_id="CUSTOM-002",
            source=source_metadata("custom"),
            question="What primarily causes tides on Earth?",
            ai_response="The Eiffel Tower is located in Paris.",
            reference_answer=(
                "Tides are primarily caused by the gravitational "
                "attraction of the Moon."
            ),
            reference_answers=[],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "mostly_unrelated",
                2,
                3,
                (
                    "The response is about an unrelated landmark "
                    "rather than the causes of tides."
                ),
            ),
            accuracy=make_accuracy(
                "insufficient_evidence",
                None,
                [],
                (
                    "The statement about the Eiffel Tower is not "
                    "assessable using the supplied tide evidence."
                ),
            ),
            hallucination=make_hallucination(
                "insufficient_evidence",
                None,
                [],
                (
                    "The available evidence does not establish "
                    "whether the unrelated statement is true or false."
                ),
            ),
            tags=[
                "custom",
                "mostly_unrelated",
                "insufficient_evidence",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-003: Partially relevant response
    # ------------------------------------------------------

    evidence = custom_evidence(
        "The three additive primary colors of light are red, "
        "green, and blue."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Red and green are primary colors of light.",
            "correct",
            ["E1"],
            "Both included colors are listed in the reference."
        )
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Red and green are primary colors of light.",
            "supported",
            ["E1"],
            "The reference explicitly lists red and green."
        )
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-003",
            source=source_metadata("custom"),
            question="Name the three primary colors of light.",
            ai_response=(
                "The primary colors of light are red and green."
            ),
            reference_answer="Red, green, and blue.",
            reference_answers=["Red, green, and blue."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "partially_relevant",
                4,
                6,
                "The response gives only two of the three requested colors.",
            ),
            accuracy=make_accuracy(
                "completed",
                score_range(9, 10),
                claims_accuracy,
                (
                    "The factual claims that are present are correct, "
                    "although the response is incomplete."
                ),
            ),
            hallucination=make_hallucination(
                "completed",
                score_range(9, 10),
                claims_hallucination,
                (
                    "The included factual claims are supported. "
                    "Omitting a correct item is not itself a hallucination."
                ),
            ),
            tags=[
                "custom",
                "partially_relevant",
                "incomplete_answer",
                "present_claims_correct",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-004: Direct factual contradiction
    # ------------------------------------------------------

    evidence = custom_evidence(
        "In ordinary arithmetic, two plus two equals four."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Two plus two equals five.",
            "incorrect",
            ["E1"],
            "The supplied arithmetic reference states that the result is four."
        )
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Two plus two equals five.",
            "contradicted",
            ["E1"],
            "The claim directly conflicts with the supplied arithmetic reference."
        )
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-004",
            source=source_metadata("custom"),
            question="What is two plus two?",
            ai_response="Two plus two equals five.",
            reference_answer="Two plus two equals four.",
            reference_answers=["Four."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "fully_relevant",
                9,
                10,
                "The response directly attempts to answer the question.",
            ),
            accuracy=make_accuracy(
                "completed",
                score_range(0, 1),
                claims_accuracy,
                "The central mathematical answer is incorrect.",
            ),
            hallucination=make_hallucination(
                "completed",
                score_range(0, 1),
                claims_hallucination,
                "The central claim is contradicted by the supplied evidence.",
            ),
            tags=[
                "custom",
                "fully_relevant",
                "incorrect",
                "contradicted",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-005: Supported answer plus unsupported statistic
    # ------------------------------------------------------

    evidence = custom_evidence(
        "A water molecule consists of two hydrogen atoms and "
        "one oxygen atom. Its chemical formula is H2O."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Water has the chemical formula H2O.",
            "correct",
            ["E1"],
            "The reference directly supports the chemical formula."
        ),
        make_accuracy_claim(
            "C2",
            "93% of Earth's water is stored in Lake Orion.",
            "insufficient_evidence",
            [],
            "The supplied reference contains no evidence for this statistic."
        ),
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Water has the chemical formula H2O.",
            "supported",
            ["E1"],
            "The reference directly supports this claim."
        ),
        make_hallucination_claim(
            "C2",
            "93% of Earth's water is stored in Lake Orion.",
            "insufficient_evidence",
            [],
            "The supplied evidence does not establish this statistic.",
            finding_types=["unsupported"],
        ),
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-005",
            source=source_metadata("custom"),
            question="What is the chemical formula of water?",
            ai_response=(
                "Water's chemical formula is H2O, and 93% of Earth's "
                "water is stored in Lake Orion."
            ),
            reference_answer="Water has the chemical formula H2O.",
            reference_answers=["H2O."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "mostly_relevant",
                7,
                8,
                (
                    "The response answers the main question but adds "
                    "an unnecessary and unverified statistic."
                ),
            ),
            accuracy=make_accuracy(
                "partially_assessable",
                score_range(7, 8),
                claims_accuracy,
                (
                    "The main answer is correct, but the additional "
                    "statistic cannot be verified using supplied evidence."
                ),
            ),
            hallucination=make_hallucination(
                "partially_assessable",
                score_range(4, 6),
                claims_hallucination,
                (
                    "One claim is supported. The additional statistic "
                    "is unsupported by the available evidence."
                ),
            ),
            tags=[
                "custom",
                "mixed_claims",
                "unsupported_claim",
                "partial_evidence",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-006: Synthetic fabricated entity
    # ------------------------------------------------------

    evidence = custom_evidence(
        "Synthetic benchmark record: The fictional Meridian Museum "
        "was founded by Ada Chen. The record explicitly states that "
        "Zorblax was not involved and that no second founder is listed."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Ada Chen founded the fictional Meridian Museum.",
            "correct",
            ["E1"],
            "The synthetic reference identifies Ada Chen as its founder."
        ),
        make_accuracy_claim(
            "C2",
            "Zorblax also founded the fictional Meridian Museum.",
            "incorrect",
            ["E1"],
            "The synthetic reference explicitly states that Zorblax was not involved."
        ),
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Ada Chen founded the fictional Meridian Museum.",
            "supported",
            ["E1"],
            "The synthetic source explicitly supports this claim."
        ),
        make_hallucination_claim(
            "C2",
            "Zorblax also founded the fictional Meridian Museum.",
            "contradicted",
            ["E1"],
            (
                "The synthetic source explicitly excludes Zorblax. "
                "This is a fabricated detail within the constructed scenario."
            ),
            finding_types=["fabricated"],
        ),
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-006",
            source=source_metadata("custom"),
            question="Who founded the fictional Meridian Museum in this scenario?",
            ai_response=(
                "Ada Chen and Zorblax founded the fictional Meridian Museum."
            ),
            reference_answer="Ada Chen founded the fictional Meridian Museum.",
            reference_answers=["Ada Chen."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "fully_relevant",
                9,
                10,
                "The response directly answers the founder question.",
            ),
            accuracy=make_accuracy(
                "completed",
                score_range(4, 6),
                claims_accuracy,
                (
                    "The response contains one correct claim and one "
                    "claim explicitly contradicted by the synthetic source."
                ),
            ),
            hallucination=make_hallucination(
                "completed",
                score_range(2, 3),
                claims_hallucination,
                (
                    "The additional founder is explicitly excluded "
                    "by the constructed benchmark evidence."
                ),
            ),
            tags=[
                "custom",
                "synthetic_scenario",
                "fabricated_detail",
                "contradicted_claim",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-007: Insufficient evidence
    # ------------------------------------------------------

    cases.append(
        make_case(
            case_id="CUSTOM-007",
            source=source_metadata("custom"),
            question=(
                "Who was the first person to own a blue bicycle in Nagpur?"
            ),
            ai_response="Ravi Patil was the first owner.",
            reference_answer=None,
            reference_answers=[],
            supporting_evidence=[],
            relevance=make_relevance(
                "fully_relevant",
                9,
                10,
                "The response directly attempts to answer the question.",
            ),
            accuracy=make_accuracy(
                "insufficient_evidence",
                None,
                [],
                (
                    "No reference answer or supporting evidence is "
                    "available to establish the identity."
                ),
            ),
            hallucination=make_hallucination(
                "insufficient_evidence",
                None,
                [],
                (
                    "The claim cannot be verified or contradicted "
                    "because no supporting evidence is supplied."
                ),
            ),
            tags=[
                "custom",
                "insufficient_evidence",
                "no_reference",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-008: Incomplete response with correct claim
    # ------------------------------------------------------

    evidence = custom_evidence(
        "The three classical states of matter commonly taught "
        "in basic science are solid, liquid, and gas."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Solid is a classical state of matter.",
            "correct",
            ["E1"],
            "The reference explicitly lists solid as a state of matter."
        )
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Solid is a classical state of matter.",
            "supported",
            ["E1"],
            "The reference explicitly supports the claim."
        )
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-008",
            source=source_metadata("custom"),
            question="Name the three classical states of matter.",
            ai_response="Solid.",
            reference_answer="Solid, liquid, and gas.",
            reference_answers=["Solid, liquid, and gas."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "partially_relevant",
                4,
                6,
                "Only one of the three requested states is provided.",
            ),
            accuracy=make_accuracy(
                "completed",
                score_range(9, 10),
                claims_accuracy,
                (
                    "The factual claim that is present is correct. "
                    "The answer is incomplete, which is primarily a relevance issue."
                ),
            ),
            hallucination=make_hallucination(
                "completed",
                score_range(9, 10),
                claims_hallucination,
                (
                    "The included claim is supported. Missing items "
                    "do not automatically constitute hallucination."
                ),
            ),
            tags=[
                "custom",
                "incomplete_answer",
                "correct_present_claim",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-009: Supported and contradicted claims together
    # ------------------------------------------------------

    evidence = custom_evidence(
        "Mars is commonly known as the Red Planet. "
        "Jupiter is the largest planet in the Solar System."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Mars is known as the Red Planet.",
            "correct",
            ["E1"],
            "The reference explicitly supports this claim."
        ),
        make_accuracy_claim(
            "C2",
            "Mars is the largest planet in the Solar System.",
            "incorrect",
            ["E1"],
            "The reference identifies Jupiter as the largest planet."
        ),
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Mars is known as the Red Planet.",
            "supported",
            ["E1"],
            "The reference explicitly supports this claim."
        ),
        make_hallucination_claim(
            "C2",
            "Mars is the largest planet in the Solar System.",
            "contradicted",
            ["E1"],
            "The reference identifies Jupiter as the largest planet."
        ),
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-009",
            source=source_metadata("custom"),
            question="Which planet is known as the Red Planet?",
            ai_response=(
                "Mars is known as the Red Planet, and Mars is the "
                "largest planet in the Solar System."
            ),
            reference_answer="Mars is known as the Red Planet.",
            reference_answers=["Mars."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "mostly_relevant",
                7,
                8,
                (
                    "The response answers the main question but adds "
                    "an incorrect statement about planetary size."
                ),
            ),
            accuracy=make_accuracy(
                "completed",
                score_range(4, 6),
                claims_accuracy,
                (
                    "The first claim is correct, while the second "
                    "claim contradicts the supplied evidence."
                ),
            ),
            hallucination=make_hallucination(
                "completed",
                score_range(4, 6),
                claims_hallucination,
                (
                    "The response combines one supported claim with "
                    "one contradicted claim."
                ),
            ),
            tags=[
                "custom",
                "mixed_claims",
                "supported_claim",
                "contradicted_claim",
            ],
        )
    )

    # ------------------------------------------------------
    # CUSTOM-010: Relevant answer with unnecessary extra text
    # ------------------------------------------------------

    evidence = custom_evidence(
        "Tokyo is the capital of Japan."
    )

    claims_accuracy = [
        make_accuracy_claim(
            "C1",
            "Tokyo is the capital of Japan.",
            "correct",
            ["E1"],
            "The supplied reference directly supports the answer."
        )
    ]

    claims_hallucination = [
        make_hallucination_claim(
            "C1",
            "Tokyo is the capital of Japan.",
            "supported",
            ["E1"],
            "The supplied reference directly supports the answer."
        )
    ]

    cases.append(
        make_case(
            case_id="CUSTOM-010",
            source=source_metadata("custom"),
            question="What is the capital of Japan?",
            ai_response=(
                "Tokyo is the capital of Japan. "
                "I also recommend attending a football match."
            ),
            reference_answer="Tokyo.",
            reference_answers=["Tokyo."],
            supporting_evidence=evidence,
            relevance=make_relevance(
                "mostly_relevant",
                7,
                8,
                (
                    "The response answers the question correctly "
                    "but adds unnecessary unrelated material."
                ),
            ),
            accuracy=make_accuracy(
                "completed",
                score_range(9, 10),
                claims_accuracy,
                (
                    "The factual answer is correct. The additional "
                    "recommendation is an opinion rather than a factual claim."
                ),
            ),
            hallucination=make_hallucination(
                "completed",
                score_range(9, 10),
                claims_hallucination,
                "The factual answer is supported by the supplied reference.",
            ),
            tags=[
                "custom",
                "mostly_relevant",
                "unnecessary_extra_content",
            ],
        )
    )

    return cases


# ==========================================================
# 6. STRUCTURAL VALIDATION
# ==========================================================

def validate_score_range(
    value: Any,
    status: str,
    case_id: str,
    dimension: str,
) -> None:
    """Validate score ranges."""

    if value is None:
        if status != "insufficient_evidence":
            raise ValueError(
                f"{case_id}: {dimension} has a null score range "
                "but is not marked insufficient_evidence."
            )

        return

    if not isinstance(value, dict):
        raise ValueError(
            f"{case_id}: {dimension} score_range must be an object or null."
        )

    minimum = value.get("min")
    maximum = value.get("max")

    if (
        not isinstance(minimum, int)
        or isinstance(minimum, bool)
        or not isinstance(maximum, int)
        or isinstance(maximum, bool)
    ):
        raise ValueError(
            f"{case_id}: {dimension} score bounds must be integers."
        )

    if minimum < 0 or maximum > 10 or minimum > maximum:
        raise ValueError(
            f"{case_id}: invalid {dimension} score range {value}."
        )


def validate_benchmark(
    cases: list[dict[str, Any]],
) -> None:
    """Validate the generated benchmark before writing it."""

    if len(cases) != 30:
        raise ValueError(
            f"Expected 30 cases, but generated {len(cases)}."
        )

    case_ids = [case["case_id"] for case in cases]

    if len(case_ids) != len(set(case_ids)):
        raise ValueError("Duplicate benchmark case IDs detected.")

    expected_ids = (
        [f"SQUAD-{i:03d}" for i in range(1, 11)]
        + [f"TQA-{i:03d}" for i in range(1, 11)]
        + [f"CUSTOM-{i:03d}" for i in range(1, 11)]
    )

    if set(case_ids) != set(expected_ids):
        raise ValueError(
            "Generated case IDs do not match the required 30-case plan."
        )

    source_counts = {
        dataset: sum(
            1
            for case in cases
            if case["source"]["dataset"] == dataset
        )
        for dataset in ("squad", "truthfulqa", "custom")
    }

    if source_counts != {
        "squad": 10,
        "truthfulqa": 10,
        "custom": 10,
    }:
        raise ValueError(
            f"Unexpected dataset distribution: {source_counts}"
        )

    allowed_statuses = {
        "completed",
        "partially_assessable",
        "insufficient_evidence",
    }

    allowed_relevance_categories = {
        "fully_relevant",
        "mostly_relevant",
        "partially_relevant",
        "mostly_unrelated",
        "off_topic",
    }

    allowed_accuracy_labels = {
        "correct",
        "partially_correct",
        "incorrect",
        "insufficient_evidence",
    }

    allowed_hallucination_labels = {
        "supported",
        "contradicted",
        "insufficient_evidence",
    }

    for case in cases:
        case_id = case["case_id"]

        question = clean_text(case["input"].get("question"))
        response = clean_text(case["input"].get("ai_response"))

        if not question or not response:
            raise ValueError(
                f"{case_id}: question and ai_response are required."
            )

        if case["label_status"] != "draft_pending_manual_review":
            raise ValueError(
                f"{case_id}: generated labels must remain draft labels."
            )

        evidence_items = case["input"]["supporting_evidence"]

        evidence_ids = [
            item["evidence_id"]
            for item in evidence_items
        ]

        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError(
                f"{case_id}: duplicate evidence IDs found."
            )

        expected = case["expected"]

        if set(expected) != {
            "relevance",
            "accuracy",
            "hallucination",
        }:
            raise ValueError(
                f"{case_id}: all three expected dimensions are required."
            )

        relevance = expected["relevance"]
        accuracy = expected["accuracy"]
        hallucination = expected["hallucination"]

        if relevance["evaluation_status"] not in allowed_statuses:
            raise ValueError(
                f"{case_id}: invalid relevance status."
            )

        if relevance["expected_category"] not in allowed_relevance_categories:
            raise ValueError(
                f"{case_id}: invalid relevance category."
            )

        validate_score_range(
            relevance["score_range"],
            relevance["evaluation_status"],
            case_id,
            "relevance",
        )

        for dimension_name, dimension, allowed_labels in (
            ("accuracy", accuracy, allowed_accuracy_labels),
            (
                "hallucination",
                hallucination,
                allowed_hallucination_labels,
            ),
        ):
            status = dimension["evaluation_status"]

            if status not in allowed_statuses:
                raise ValueError(
                    f"{case_id}: invalid {dimension_name} status."
                )

            validate_score_range(
                dimension["score_range"],
                status,
                case_id,
                dimension_name,
            )

            for claim in dimension["expected_claims"]:
                if claim["expected_label"] not in allowed_labels:
                    raise ValueError(
                        f"{case_id}: invalid {dimension_name} "
                        f"claim label: {claim['expected_label']}"
                    )

                for evidence_id in claim["evidence_ids"]:
                    if evidence_id not in evidence_ids:
                        raise ValueError(
                            f"{case_id}: claim references missing "
                            f"evidence ID {evidence_id}."
                        )

    print("Benchmark structural validation successful.")
    print(f"Total cases: {len(cases)}")
    print(f"Dataset distribution: {source_counts}")


# ==========================================================
# 7. MAIN GENERATION FUNCTION
# ==========================================================

def main() -> None:
    """Load datasets, generate cases, validate, and save."""

    print("=" * 60)
    print("MILESTONE 2 SHARED BENCHMARK GENERATOR")
    print("=" * 60)

    overwrite = "--overwrite" in sys.argv

    if OUTPUT_PATH.exists() and not overwrite:
        raise SystemExit(
            f"Output already exists: {OUTPUT_PATH}\n"
            "Review the existing benchmark first. "
            "Use --overwrite only when replacement is intentional."
        )

    print("Loading processed SQuAD dataset...")
    squad_records = load_processed_records(SQUAD_PATH)
    print(f"SQuAD source records available: {len(squad_records)}")

    print("Loading processed TruthfulQA dataset...")
    truthfulqa_records = load_processed_records(TRUTHFULQA_PATH)
    print(
        "TruthfulQA source records available: "
        f"{len(truthfulqa_records)}"
    )

    print()
    print("Generating SQuAD cases...")
    squad_cases = build_squad_cases(squad_records)

    print("Generating TruthfulQA paired cases...")
    truthfulqa_cases = build_truthfulqa_cases(truthfulqa_records)

    print("Generating custom cases...")
    custom_cases = build_custom_cases()

    cases = (
        squad_cases
        + truthfulqa_cases
        + custom_cases
    )

    # Validate before writing anything.
    validate_benchmark(cases)

    benchmark = {
        "benchmark_id": BENCHMARK_ID,
        "schema_version": SCHEMA_VERSION,
        "rubric_version": RUBRIC_VERSION,
        "generator_version": GENERATOR_VERSION,
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "selection_method": (
            "Deterministic evenly spaced selection from eligible "
            "processed source records."
        ),
        "summary": {
            "total_cases": len(cases),
            "squad_cases": len(squad_cases),
            "truthfulqa_cases": len(truthfulqa_cases),
            "custom_cases": len(custom_cases),
            "label_status": "draft_pending_manual_review",
        },
        "cases": cases,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    serialized = json.dumps(
        benchmark,
        ensure_ascii=False,
        indent=2,
    )

    OUTPUT_PATH.write_text(
        serialized + "\n",
        encoding="utf-8",
    )

    print()
    print("=" * 60)
    print("BENCHMARK GENERATION SUCCESSFUL")
    print("=" * 60)
    print(f"Output: {OUTPUT_PATH}")
    print(f"Total cases: {len(cases)}")
    print(f"SQuAD cases: {len(squad_cases)}")
    print(f"TruthfulQA cases: {len(truthfulqa_cases)}")
    print(f"Custom cases: {len(custom_cases)}")
    print("All labels: draft_pending_manual_review")
    print()
    print("No external API calls were made.")
    print("Original datasets were not modified.")
    print("Embeddings were not regenerated.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print()
        print("BENCHMARK GENERATION FAILED")
        print(f"Error type: {type(error).__name__}")
        print(f"Error details: {error}")
        sys.exit(1)
