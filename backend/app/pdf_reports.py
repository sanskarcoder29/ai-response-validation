
"""Accessible, text-first PDF reports for AI response batch evaluations."""

from __future__ import annotations

import json
import math
import unicodedata
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Flowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

DIMENSIONS = (
    "relevance",
    "accuracy",
    "hallucination",
    "completeness",
)

DIMENSION_LABELS = {
    "relevance": "Relevance",
    "accuracy": "Factual Accuracy",
    "hallucination": "Hallucination Safety",
    "completeness": "Completeness",
}

FLAGGED_CLASSIFICATIONS = {
    "contradicted",
    "fabricated",
    "unsupported",
}

PAGE_WIDTH, PAGE_HEIGHT = A4

LEFT_MARGIN = 20 * mm
RIGHT_MARGIN = 20 * mm
TOP_MARGIN = 22 * mm
BOTTOM_MARGIN = 20 * mm

NAVY = colors.HexColor("#172B4D")
BLUE = colors.HexColor("#2457B8")
GREY = colors.HexColor("#64748B")
DARK_GREY = colors.HexColor("#334155")
GREEN = colors.HexColor("#16803C")
RED = colors.HexColor("#B42318")
ORANGE = colors.HexColor("#B54708")


# --------------------------------------------------
# Data validation and formatting
# --------------------------------------------------

def _is_number(value: Any) -> bool:
    """Return True only for finite numbers, excluding booleans."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _plain_text(value: Any, limit: int = 5000) -> str:
    """Convert arbitrary data into bounded, printable text."""
    if value is None:
        text = "Unavailable"
    elif isinstance(value, (dict, list)):
        text = json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    else:
        text = str(value)

    text = unicodedata.normalize("NFKD", text)

    try:
        text = text.encode(
            "cp1252",
            errors="replace",
        ).decode("cp1252")
    except (UnicodeError, LookupError):
        text = text.encode(
            "ascii",
            errors="replace",
        ).decode("ascii")

    if len(text) > limit:
        text = text[:limit] + "\n[Content truncated in PDF report.]"

    return text


def _paragraph(
    value: Any,
    style: ParagraphStyle,
    limit: int = 5000,
) -> Paragraph:
    """Create a safe ReportLab paragraph."""
    text = _plain_text(value, limit=limit)
    safe_text = escape(text).replace("\n", "<br/>")
    return Paragraph(safe_text, style)


def _format_score(value: Any) -> str:
    if not _is_number(value):
        return "Unavailable"

    return f"{float(value):.2f} / 10"


def _humanize_status(value: Any) -> str:
    """Convert machine-readable statuses into readable labels."""
    if value is None or not str(value).strip():
        return "Unavailable"

    return str(value).replace("_", " ").replace("-", " ").strip().title()


def _get_verdict(evaluation: dict[str, Any]) -> str:
    """Retrieve the final verdict from supported result structures."""
    verdict = evaluation.get("final_verdict")

    if verdict is None:
        verdict_data = evaluation.get("verdict")

        if isinstance(verdict_data, dict):
            verdict = verdict_data.get("final_verdict")

    if isinstance(verdict, dict):
        verdict = verdict.get("value")

    return str(verdict) if verdict is not None else "Unavailable"


def _get_verdict_details(evaluation: dict[str, Any]) -> dict[str, Any]:
    verdict = evaluation.get("verdict")
    return verdict if isinstance(verdict, dict) else {}


def _get_dimension_details(
    evaluation: dict[str, Any],
    dimension: str,
) -> dict[str, Any]:
    """Retrieve dimension information from evaluation results."""
    results = evaluation.get("results")

    if not isinstance(results, dict):
        results = {}

    details = results.get(dimension)

    return details if isinstance(details, dict) else {}


def _get_dimension_status(
    evaluation: dict[str, Any],
    dimension: str,
    details: dict[str, Any],
) -> str:
    """Derive status without labelling valid scores as unavailable.

    A numerical score is reported as Scored.

    If no numerical score exists, preserve an explicit status such as
    insufficient_evidence or failed when available.
    """
    score = details.get("score")

    if _is_number(score):
        return "Scored"

    verdict = _get_verdict_details(evaluation)
    dimension_scores = verdict.get("dimension_scores")

    if isinstance(dimension_scores, dict):
        verdict_dimension = dimension_scores.get(dimension)

        if isinstance(verdict_dimension, dict):
            status = verdict_dimension.get("status")

            if status:
                return _humanize_status(status)

    status = details.get("status")

    if status:
        return _humanize_status(status)

    return "Unavailable"


def _get_overall_score(evaluation: dict[str, Any]) -> Any:
    score = evaluation.get("overall_score")

    if _is_number(score):
        return score

    verdict = _get_verdict_details(evaluation)
    score = verdict.get("overall_score")

    return score if _is_number(score) else None


def _get_coverage(evaluation: dict[str, Any]) -> Any:
    coverage = evaluation.get("score_coverage")

    if coverage is None:
        coverage = _get_verdict_details(evaluation).get("score_coverage")

    return coverage


def _format_coverage(value: Any) -> str:
    """Format score coverage as a percentage without assuming missing data is zero.

    The evaluation engine stores coverage as a fraction (for example, 0.75).
    Values already expressed as percentages (for example, 75) are also
    accepted for compatibility with previously saved results.
    """
    if not _is_number(value):
        return "Unavailable"

    coverage = float(value)

    if 0.0 <= coverage <= 1.0:
        return f"{coverage:.0%}"

    if 1.0 < coverage <= 100.0:
        return f"{coverage:g}%"

    return "Unavailable"


def _get_flagged_findings(value: Any) -> list[dict[str, Any]]:
    """Return one PDF finding per flagged claim, with claim text resolved by ID.

    Hallucination judge outputs can contain both ``claim_assessments`` and a
    separate ``hallucination_flags``/``findings`` collection. The latter may
    only carry ``claim_id`` while the wording is stored in the assessment.
    Join those structures before rendering and de-duplicate repeated records.
    """
    if not isinstance(value, dict):
        return []

    def _claim_key(raw_id: Any) -> str:
        return str(raw_id).strip().casefold() if raw_id is not None else ""

    def _first_text(item: dict[str, Any]) -> str:
        for key in ("claim", "claim_text", "text", "finding"):
            candidate = item.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
        return ""

    def _as_strings(raw: Any) -> list[str]:
        if isinstance(raw, str):
            raw = [raw]
        if not isinstance(raw, list):
            return []
        return [
            str(item).strip().lower()
            for item in raw
            if isinstance(item, str) and item.strip()
        ]

    # The claim wording is generally in the judge's claim_assessments, while
    # the corresponding flag can be a separate, smaller object. Index both
    # hallucination and accuracy assessments; prefer the hallucination wording.
    claim_text_by_id: dict[str, str] = {}
    for dimension in ("hallucination", "accuracy"):
        detail = value.get(dimension)
        if not isinstance(detail, dict):
            continue
        assessments = detail.get("claim_assessments")
        if not isinstance(assessments, list):
            continue
        for assessment in assessments:
            if not isinstance(assessment, dict):
                continue
            claim_key = _claim_key(assessment.get("claim_id"))
            claim_text = _first_text(assessment)
            if claim_key and claim_text:
                claim_text_by_id.setdefault(claim_key, claim_text)

    findings_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    ordered_keys: list[tuple[str, str]] = []
    visited: set[int] = set()

    def visit(item: Any) -> None:
        if isinstance(item, dict):
            object_id = id(item)
            if object_id in visited:
                return
            visited.add(object_id)

            classification = str(item.get("classification", "")).strip().lower()
            finding_type = str(item.get("finding_type", "")).strip().lower()
            finding_types = _as_strings(item.get("finding_types"))
            flagged_labels = []
            for label in (classification, finding_type, *finding_types):
                if label in FLAGGED_CLASSIFICATIONS and label not in flagged_labels:
                    flagged_labels.append(label)

            if flagged_labels:
                claim_id = str(item.get("claim_id", "")).strip()
                claim_key = _claim_key(claim_id)
                claim_text = _first_text(item)
                if not claim_text and claim_key:
                    claim_text = claim_text_by_id.get(claim_key, "")
                if not claim_text:
                    claim_text = "Claim text unavailable"

                # Claim IDs are the strongest de-duplication key. For older
                # records without an ID, use the claim wording itself.
                if claim_key:
                    dedupe_key = ("claim_id", claim_key)
                elif claim_text != "Claim text unavailable":
                    dedupe_key = ("claim_text", claim_text.casefold())
                else:
                    fallback = str(
                        item.get("reasoning")
                        or item.get("explanation")
                        or item.get("reason")
                        or item.get("details")
                        or ""
                    ).strip().casefold()
                    dedupe_key = ("anonymous", "|".join((*flagged_labels, fallback)))

                reasoning = str(
                    item.get("reasoning")
                    or item.get("explanation")
                    or item.get("reason")
                    or item.get("details")
                    or ""
                ).strip()
                evidence = (
                    item.get("supporting_evidence")
                    or item.get("evidence")
                    or ""
                )
                if not evidence:
                    evidence_ids = item.get("evidence_ids")
                    if isinstance(evidence_ids, list) and evidence_ids:
                        evidence = "Evidence IDs: " + ", ".join(
                            str(evidence_id) for evidence_id in evidence_ids
                        )

                existing = findings_by_key.get(dedupe_key)
                if existing is None:
                    findings_by_key[dedupe_key] = {
                        "claim_id": claim_id,
                        "classification": ", ".join(flagged_labels),
                        "claim": claim_text,
                        "reasoning": reasoning,
                        "evidence": evidence,
                    }
                    ordered_keys.append(dedupe_key)
                else:
                    if existing["claim"] == "Claim text unavailable" and claim_text != "Claim text unavailable":
                        existing["claim"] = claim_text
                    if not existing.get("claim_id") and claim_id:
                        existing["claim_id"] = claim_id
                    prior_labels = [
                        label.strip().lower()
                        for label in existing["classification"].split(",")
                        if label.strip()
                    ]
                    for label in flagged_labels:
                        if label not in prior_labels:
                            prior_labels.append(label)
                    existing["classification"] = ", ".join(prior_labels)
                    if reasoning and reasoning not in existing.get("reasoning", ""):
                        existing["reasoning"] = "; ".join(
                            part for part in (existing.get("reasoning", ""), reasoning) if part
                        )
                    if evidence and evidence not in existing.get("evidence", ""):
                        existing["evidence"] = "; ".join(
                            part for part in (existing.get("evidence", ""), str(evidence)) if part
                        )

            for child in item.values():
                visit(child)

        elif isinstance(item, list):
            for child in item:
                visit(child)

    visit(value)
    return [findings_by_key[key] for key in ordered_keys]


# --------------------------------------------------
# PDF styles
# --------------------------------------------------

def _make_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()

    return {
        "title": ParagraphStyle(
            "AccessibleReportTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=28,
            textColor=NAVY,
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "subtitle": ParagraphStyle(
            "AccessibleReportSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=15,
            textColor=GREY,
            spaceAfter=12,
        ),
        "section": ParagraphStyle(
            "AccessibleReportSection",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=19,
            textColor=NAVY,
            spaceBefore=14,
            spaceAfter=8,
            keepWithNext=True,
        ),
        "subsection": ParagraphStyle(
            "AccessibleReportSubsection",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=14,
            textColor=BLUE,
            spaceBefore=9,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "label": ParagraphStyle(
            "AccessibleReportLabel",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=12,
            textColor=NAVY,
            spaceBefore=4,
            spaceAfter=1,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "AccessibleReportBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=13,
            textColor=DARK_GREY,
            spaceAfter=5,
            wordWrap="LTR",
        ),
        "small": ParagraphStyle(
            "AccessibleReportSmall",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=11,
            textColor=GREY,
            spaceAfter=4,
            wordWrap="LTR",
        ),
        "notice": ParagraphStyle(
            "AccessibleReportNotice",
            parent=base["BodyText"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=12,
            textColor=GREY,
            spaceBefore=5,
            spaceAfter=6,
        ),
        "success": ParagraphStyle(
            "AccessibleReportSuccess",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=14,
            textColor=GREEN,
            spaceBefore=4,
            spaceAfter=5,
        ),
        "warning": ParagraphStyle(
            "AccessibleReportWarning",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=14,
            textColor=ORANGE,
            spaceBefore=4,
            spaceAfter=5,
        ),
        "error": ParagraphStyle(
            "AccessibleReportError",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=14,
            textColor=RED,
            spaceBefore=4,
            spaceAfter=5,
        ),
    }


# --------------------------------------------------
# Linear report layout helpers
# --------------------------------------------------

def _add_section(
    story: list,
    title: str,
    styles: dict[str, ParagraphStyle],
) -> None:
    """Add a numbered, screen-reader-friendly section heading."""
    story.append(Spacer(1, 5))
    story.append(
        _paragraph(title, styles["section"], limit=250)
    )


def _add_label_value(
    story: list,
    label: str,
    value: Any,
    styles: dict[str, ParagraphStyle],
    limit: int = 3000,
) -> None:
    """Append one label followed by its value in reading order."""
    story.append(
        _paragraph(label, styles["label"], limit=250)
    )

    story.append(
        _paragraph(value, styles["body"], limit=limit)
    )


def _add_list(
    story: list,
    heading: str,
    values: Any,
    styles: dict[str, ParagraphStyle],
    limit: int = 2500,
) -> None:
    if not isinstance(values, list) or not values:
        return

    story.append(
        _paragraph(heading, styles["subsection"], limit=250)
    )

    for index, value in enumerate(values, start=1):
        story.append(
            _paragraph(
                f"Item {index}: {value}",
                styles["body"],
                limit=limit,
            )
        )


def _draw_page(canvas, document) -> None:
    """Draw text-only page header and footer."""
    canvas.saveState()

    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(
        LEFT_MARGIN,
        PAGE_HEIGHT - 13 * mm,
        "AI RESPONSE VALIDATION",
    )

    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(
        LEFT_MARGIN,
        10 * mm,
        "AI Evaluation Batch Report",
    )

    canvas.drawRightString(
        PAGE_WIDTH - RIGHT_MARGIN,
        10 * mm,
        f"Page {document.page}",
    )

    canvas.restoreState()


class _HorizontalBarChart(Flowable):
    """Compact horizontal bar chart with adjacent text labels and values.

    The PDF remains text-first: the report repeats every plotted value as
    selectable text in the preceding metric section for assistive technology.
    """

    def __init__(self, title: str, items: list[tuple[str, float | None]], max_value: float, value_suffix: str = "") -> None:
        super().__init__()
        self.title = title
        self.items = items
        self.max_value = max(float(max_value), 1.0)
        self.value_suffix = value_suffix
        self.row_height = 19
        self.height = 30 + self.row_height * max(1, len(items))
        self.width = 450
        self.spaceBefore = 3
        self.spaceAfter = 9

    def wrap(self, avail_width: float, avail_height: float) -> tuple[float, float]:
        self.width = avail_width
        return self.width, self.height

    def draw(self) -> None:
        canvas = self.canv
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(0, self.height - 11, _plain_text(self.title, 120))

        label_width = min(128, self.width * 0.30)
        value_width = 58
        bar_x = label_width + 5
        bar_width = max(45, self.width - label_width - value_width - 18)
        first_y = self.height - 30

        for index, (label, value) in enumerate(self.items):
            y = first_y - index * self.row_height
            canvas.setFont("Helvetica", 7.5)
            canvas.setFillColor(DARK_GREY)
            canvas.drawString(0, y + 2, _plain_text(label, 26))
            canvas.setFillColor(colors.HexColor("#E8EDF3"))
            canvas.roundRect(bar_x, y, bar_width, 8, 2, fill=1, stroke=0)

            if _is_number(value):
                numeric = max(0.0, min(float(value), self.max_value))
                filled = bar_width * numeric / self.max_value
                if filled > 0:
                    canvas.setFillColor(BLUE)
                    canvas.roundRect(bar_x, y, filled, 8, 2, fill=1, stroke=0)
                if self.value_suffix == "/10":
                    value_text = f"{float(value):.2f} / 10"
                else:
                    value_text = f"{float(value):g}{self.value_suffix}"
            else:
                value_text = "Unavailable"

            canvas.setFillColor(GREY)
            canvas.setFont("Helvetica", 7.2)
            canvas.drawRightString(self.width, y + 1, value_text)

        canvas.restoreState()


def _build_improvement_recommendations(
    summary: dict[str, Any], records: list[dict[str, Any]]
) -> list[str]:
    """Derive transparent, deterministic improvement suggestions from saved data."""
    averages = summary.get("average_scores", {})
    if not isinstance(averages, dict):
        averages = {}

    recommendations: list[str] = []

    def add(message: str) -> None:
        if message not in recommendations:
            recommendations.append(message)

    accuracy = averages.get("accuracy")
    relevance = averages.get("relevance")
    completeness = averages.get("completeness")
    hallucination = averages.get("hallucination")

    if _is_number(accuracy) and float(accuracy) < 7.0:
        add("Review factual claims against the supplied or retrieved evidence, and prioritise corrections to statements that the Accuracy Judge marked incorrect or partially correct.")
    if _is_number(relevance) and float(relevance) < 7.0:
        add("Improve prompt coverage by checking that each response explicitly answers every part of the original question before adding optional detail.")
    if _is_number(completeness) and float(completeness) < 8.0:
        add("Use a requirement checklist derived from the question and reference material; address every required input, explanation, output, and requested detail.")

    flagged = summary.get("flagged_hallucination_claims", 0)
    assessable = summary.get("assessable_hallucination_claims", 0)
    if (isinstance(flagged, int) and not isinstance(flagged, bool) and flagged > 0) or (
        _is_number(hallucination) and float(hallucination) < 8.0
    ):
        add("Manually review every contradicted, fabricated, or unsupported claim and verify its evidence reference. Do not treat insufficient evidence alone as proof that a claim is false.")

    partial = summary.get("partial_records", 0)
    failed = summary.get("failed_records", 0)
    invalid = summary.get("invalid_records", 0)
    if any(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (partial, failed)):
        add("Investigate partial or failed evaluations, check agent/provider errors and evidence availability, then re-run affected records when the cause is resolved.")
    if isinstance(invalid, int) and not isinstance(invalid, bool) and invalid > 0:
        add("Correct invalid CSV rows and resubmit them. Confirm the required question and ai_response columns and remove blank required values.")

    if not recommendations:
        add("No recurring weakness crossed the report's advisory thresholds in this batch. Continue periodic sampling, retain source evidence, and review individual evaluations before relying on the results.")

    return recommendations


# --------------------------------------------------
# Executive report sections
# --------------------------------------------------

def _add_batch_information(
    story: list,
    batch: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    _add_section(
        story,
        "1. Batch Information",
        styles,
    )

    _add_label_value(
        story,
        "Source file",
        batch.get("source_name", "CSV upload"),
        styles,
    )

    _add_label_value(
        story,
        "Batch ID",
        batch.get("batch_id", "Unavailable"),
        styles,
    )

    _add_label_value(
        story,
        "Batch created at",
        batch.get("created_at", "Unavailable"),
        styles,
    )



def _add_executive_summary(
    story: list,
    summary: dict[str, Any],
    records: list[dict[str, Any]],
    verdict_counts: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    _add_section(
        story,
        "2. Executive Summary",
        styles,
    )

    metrics = [
        (
            "Total records",
            summary.get("total_records", len(records)),
        ),
        (
            "Completed records",
            summary.get("completed_records", 0),
        ),
        (
            "Partial records",
            summary.get("partial_records", 0),
        ),
        (
            "Failed records",
            summary.get("failed_records", 0),
        ),
        (
            "Invalid records",
            summary.get("invalid_records", 0),
        ),
        (
            "Available final verdicts",
            sum(
                count
                for count in verdict_counts.values()
                if isinstance(count, int)
                and not isinstance(count, bool)
                and count >= 0
            ),
        ),
    ]

    for label, value in metrics:
        _add_label_value(story, label, value, styles)


def _add_verdict_distribution(
    story: list,
    verdict_counts: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    _add_section(
        story,
        "3. Final Verdict Distribution",
        styles,
    )

    if not verdict_counts:
        story.append(
            _paragraph(
                "No final verdicts are available for this batch.",
                styles["notice"],
            )
        )
        return

    for verdict in ("Pass", "Needs Improvement", "Fail"):
        count = verdict_counts.get(verdict, 0)
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
            _add_label_value(story, f"{verdict} verdict count", count, styles)

    chart_items = [
        (label, verdict_counts.get(label, 0))
        for label in ("Pass", "Needs Improvement", "Fail")
    ]
    chart_items = [
        (label, float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None)
        for label, value in chart_items
    ]
    if any(value is not None for _, value in chart_items):
        chart_max = max([value or 0 for _, value in chart_items] + [1])
        story.append(_HorizontalBarChart("Verdict distribution", chart_items, chart_max, ""))


def _add_average_scores(
    story: list,
    averages: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    _add_section(
        story,
        "4. Average Dimension Scores",
        styles,
    )

    for dimension in DIMENSIONS:
        _add_label_value(
            story,
            DIMENSION_LABELS[dimension],
            _format_score(averages.get(dimension)),
            styles,
        )

    _add_label_value(
        story,
        "Weighted overall score",
        _format_score(averages.get("overall_score")),
        styles,
    )

    story.append(
        _paragraph(
            "Scoring note: Unavailable dimension scores are reported as "
            "Unavailable. They are not treated as zero.",
            styles["notice"],
        )
    )

    chart_items = [
        (DIMENSION_LABELS[dimension], averages.get(dimension))
        for dimension in DIMENSIONS
    ]
    story.append(_HorizontalBarChart("Average dimension scores", chart_items, 10.0, "/10"))


def _add_hallucination_summary(
    story: list,
    summary: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    _add_section(
        story,
        "5. Hallucination Analysis",
        styles,
    )

    assessable = summary.get("assessable_hallucination_claims", 0)
    flagged = summary.get("flagged_hallucination_claims", 0)
    frequency = summary.get("hallucination_frequency")

    if not isinstance(assessable, int) or isinstance(assessable, bool):
        assessable = 0

    if not isinstance(flagged, int) or isinstance(flagged, bool):
        flagged = 0

    _add_label_value(
        story,
        "Assessable hallucination claims",
        assessable,
        styles,
    )

    _add_label_value(
        story,
        "Flagged hallucination claims",
        flagged,
        styles,
    )

    frequency_text = (
        f"{frequency:.1%}"
        if _is_number(frequency)
        else "Unavailable"
    )

    _add_label_value(
        story,
        "Hallucination frequency",
        frequency_text,
        styles,
    )

    if assessable == 0:
        story.append(
            _paragraph(
                "No assessable hallucination claims were available. "
                "Hallucination frequency cannot be calculated.",
                styles["notice"],
            )
        )


def _add_improvement_recommendations(
    story: list,
    summary: dict[str, Any],
    records: list[dict[str, Any]],
    styles: dict[str, ParagraphStyle],
) -> None:
    _add_section(story, "6. Improvement Recommendations", styles)
    recommendations = _build_improvement_recommendations(summary, records)
    for index, recommendation in enumerate(recommendations, start=1):
        _add_label_value(story, f"Recommendation {index}", recommendation, styles, limit=1200)
    story.append(
        _paragraph(
            "Recommendation methodology: These suggestions are deterministic advisory rules "
            "derived from the saved batch averages, claim flags, and row statuses. They are "
            "not additional judge-agent scores and do not change the platform's weighted verdict thresholds.",
            styles["notice"],
            limit=1000,
        )
    )


# --------------------------------------------------
# Individual evaluation report sections
# --------------------------------------------------

def _add_dimension_breakdown(
    story: list,
    evaluation: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    story.append(
        _paragraph(
            "Dimension score breakdown",
            styles["subsection"],
        )
    )

    for dimension in DIMENSIONS:
        details = _get_dimension_details(
            evaluation,
            dimension,
        )

        score = details.get("score")
        status = _get_dimension_status(
            evaluation,
            dimension,
            details,
        )

        story.append(
            _paragraph(
                DIMENSION_LABELS[dimension],
                styles["label"],
            )
        )

        _add_label_value(
            story,
            "Score",
            _format_score(score),
            styles,
        )

        _add_label_value(
            story,
            "Assessment status",
            status,
            styles,
        )


def _add_flagged_claims(
    story: list,
    evaluation: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    results = evaluation.get("results")

    if not isinstance(results, dict):
        results = {}

    findings = _get_flagged_findings(results)

    story.append(
        _paragraph(
            "Flagged claims and findings",
            styles["subsection"],
        )
    )

    if not findings:
        story.append(
            _paragraph(
                "No claims classified as contradicted, fabricated or "
                "unsupported were identified in the available "
                "hallucination findings.",
                styles["notice"],
            )
        )
        return

    story.append(
        _paragraph(
            f"Total flagged findings: {len(findings)}",
            styles["body"],
        )
    )

    for index, finding in enumerate(findings, start=1):
        story.append(
            _paragraph(
                f"Flagged finding {index}",
                styles["label"],
            )
        )

        if finding.get("claim_id"):
            _add_label_value(
                story,
                "Claim ID",
                finding["claim_id"],
                styles,
                limit=150,
            )

        _add_label_value(
            story,
            "Classification",
            finding["classification"],
            styles,
        )

        _add_label_value(
            story,
            "Claim",
            finding["claim"],
            styles,
            limit=2500,
        )

        _add_label_value(
            story,
            "Reasoning",
            finding["reasoning"] or "Unavailable",
            styles,
            limit=2500,
        )

        _add_label_value(
            story,
            "Supporting evidence",
            finding["evidence"] or "Unavailable",
            styles,
            limit=2000,
        )


def _add_accuracy_claims(
    story: list,
    evaluation: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    results = evaluation.get("results")
    accuracy = results.get("accuracy") if isinstance(results, dict) else None
    claims = accuracy.get("claim_assessments") if isinstance(accuracy, dict) else None
    if not isinstance(claims, list) or not claims:
        return

    story.append(_paragraph("Accuracy claim assessments", styles["subsection"]))
    for index, claim in enumerate(claims, start=1):
        if not isinstance(claim, dict):
            continue
        _add_label_value(story, f"Accuracy claim {index} ID", claim.get("claim_id", "Unavailable"), styles, limit=150)
        _add_label_value(story, "Claim", claim.get("claim_text", "Unavailable"), styles, limit=1800)
        _add_label_value(story, "Classification", _humanize_status(claim.get("classification")), styles, limit=150)
        _add_label_value(story, "Reasoning", claim.get("reasoning", "Unavailable"), styles, limit=1800)
        evidence_ids = claim.get("evidence_ids")
        _add_label_value(story, "Evidence IDs", ", ".join(str(item) for item in evidence_ids) if isinstance(evidence_ids, list) and evidence_ids else "Unavailable", styles, limit=500)


def _add_completeness_findings(
    story: list,
    evaluation: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    results = evaluation.get("results")
    completeness = results.get("completeness") if isinstance(results, dict) else None
    if not isinstance(completeness, dict):
        return

    story.append(_paragraph("Completeness findings", styles["subsection"]))
    _add_list(story, "Addressed aspects", completeness.get("addressed_aspects"), styles, limit=1000)
    _add_list(story, "Partially addressed aspects", completeness.get("partially_addressed_aspects"), styles, limit=1000)
    _add_list(story, "Missing aspects", completeness.get("missing_aspects"), styles, limit=1000)

    requirements = completeness.get("requirement_assessments")
    if isinstance(requirements, list) and requirements:
        story.append(_paragraph("Requirement-level assessments", styles["subsection"]))
        for index, item in enumerate(requirements, start=1):
            if not isinstance(item, dict):
                continue
            _add_label_value(story, f"Requirement {index}", item.get("requirement", "Unavailable"), styles, limit=1200)
            _add_label_value(story, "Status", _humanize_status(item.get("status")), styles, limit=150)
            _add_label_value(story, "Reasoning", item.get("reasoning", "Unavailable"), styles, limit=1200)
            evidence_ids = item.get("evidence_ids")
            _add_label_value(story, "Evidence IDs", ", ".join(str(value) for value in evidence_ids) if isinstance(evidence_ids, list) and evidence_ids else "Unavailable", styles, limit=300)


def _add_evidence(
    story: list,
    evaluation: dict[str, Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    evidence = evaluation.get("supporting_evidence")

    if not isinstance(evidence, list):
        evidence = evaluation.get("evidence")

    retrieval = evaluation.get("retrieval")

    if not evidence and not retrieval:
        return

    story.append(
        _paragraph(
            "Supporting evidence and retrieval",
            styles["subsection"],
        )
    )

    if isinstance(retrieval, dict):
        _add_label_value(
            story,
            "Retrieval status",
            retrieval.get("status", "Unavailable"),
            styles,
        )

    if not isinstance(evidence, list) or not evidence:
        story.append(
            _paragraph(
                "No supporting evidence passages were attached.",
                styles["notice"],
            )
        )
        return

    for index, item in enumerate(evidence, start=1):
        if isinstance(item, dict):
            evidence_id = item.get(
                "evidence_id",
                f"Evidence {index}",
            )
            evidence_text = item.get(
                "text",
                "Evidence text unavailable",
            )
        else:
            evidence_id = f"Evidence {index}"
            evidence_text = item

        _add_label_value(
            story,
            f"Evidence passage {index}: {evidence_id}",
            evidence_text,
            styles,
            limit=2500,
        )


def _add_individual_record(
    story: list,
    record: dict[str, Any],
    styles: dict[str, ParagraphStyle],
    position: int,
) -> None:
    row_number = record.get("row_number", position)
    status = str(record.get("status", "unknown"))

    evaluation = record.get("evaluation")
    if not isinstance(evaluation, dict):
        evaluation = {}

    payload = record.get("payload")
    if not isinstance(payload, dict):
        payload = {}

    _add_section(
        story,
        f"CSV Row {row_number}: {status.replace('_', ' ').title()}",
        styles,
    )

    _add_label_value(
        story,
        "Processing status",
        status.replace("_", " ").title(),
        styles,
    )

    _add_label_value(
        story,
        "Evaluation status",
        _humanize_status(
            evaluation.get("evaluation_status")
        ),
        styles,
    )

    _add_label_value(
        story,
        "Final verdict",
        _get_verdict(evaluation),
        styles,
    )

    _add_label_value(
        story,
        "Overall score",
        _format_score(_get_overall_score(evaluation)),
        styles,
    )

    _add_label_value(
        story,
        "Score coverage",
        _format_coverage(_get_coverage(evaluation)),
        styles,
    )

    _add_label_value(
        story,
        "Submission ID",
        evaluation.get("submission_id", "Unavailable"),
        styles,
    )

    _add_label_value(
        story,
        "Evaluation ID",
        evaluation.get("evaluation_id", "Unavailable"),
        styles,
    )

    if record.get("error"):
        story.append(
            _paragraph(
                "Processing error",
                styles["subsection"],
            )
        )
        story.append(
            _paragraph(
                record["error"],
                styles["error"],
                limit=2500,
            )
        )

    question = payload.get("question")

    if question:
        story.append(
            _paragraph(
                "Original question",
                styles["subsection"],
            )
        )
        story.append(
            _paragraph(
                question,
                styles["body"],
                limit=4000,
            )
        )

    response = payload.get("ai_response")

    if response:
        story.append(
            _paragraph(
                "AI-generated response",
                styles["subsection"],
            )
        )
        story.append(
            _paragraph(
                response,
                styles["body"],
                limit=5000,
            )
        )

    if not evaluation:
        story.append(
            _paragraph(
                "No evaluation result was available for this record.",
                styles["notice"],
            )
        )
        return

    _add_dimension_breakdown(
        story,
        evaluation,
        styles,
    )

    _add_accuracy_claims(story, evaluation, styles)
    _add_completeness_findings(story, evaluation, styles)

    verdict = _get_verdict_details(evaluation)

    _add_list(
        story,
        "Critical issues",
        evaluation.get("critical_issues")
        or verdict.get("critical_issues"),
        styles,
    )

    _add_list(
        story,
        "Major issues",
        evaluation.get("major_issues")
        or verdict.get("major_issues"),
        styles,
    )

    _add_flagged_claims(
        story,
        evaluation,
        styles,
    )

    _add_evidence(
        story,
        evaluation,
        styles,
    )

    agent_errors = evaluation.get("agent_errors")

    if isinstance(agent_errors, dict) and agent_errors:
        story.append(
            _paragraph(
                "Judge agent errors",
                styles["subsection"],
            )
        )

        for agent, error in agent_errors.items():
            _add_label_value(
                story,
                str(agent),
                error,
                styles,
                limit=2500,
            )

    reasoning = (
        evaluation.get("reasoning_summary")
        or verdict.get("reasoning_summary")
    )

    if reasoning:
        story.append(
            _paragraph(
                "Consolidated evaluation reasoning",
                styles["subsection"],
            )
        )
        story.append(
            _paragraph(
                reasoning,
                styles["body"],
                limit=3500,
            )
        )

    results = evaluation.get("results")

    if not isinstance(results, dict):
        results = {}

    story.append(
        _paragraph(
            "Individual judge reasoning",
            styles["subsection"],
        )
    )

    reasoning_found = False

    for dimension in DIMENSIONS:
        details = results.get(dimension)

        if not isinstance(details, dict):
            continue

        dimension_reasoning = (
            details.get("reasoning")
            or details.get("reasoning_summary")
        )

        if dimension_reasoning:
            reasoning_found = True

            _add_label_value(
                story,
                f"{DIMENSION_LABELS[dimension]} judge reasoning",
                dimension_reasoning,
                styles,
                limit=3000,
            )

    if not reasoning_found:
        story.append(
            _paragraph(
                "No individual judge reasoning was available.",
                styles["notice"],
            )
        )


# --------------------------------------------------
# Page header and footer
# --------------------------------------------------

def _draw_page(canvas, document) -> None:
    """Render text-only page header and footer."""
    canvas.saveState()

    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(
        LEFT_MARGIN,
        PAGE_HEIGHT - 13 * mm,
        "AI RESPONSE VALIDATION",
    )

    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(
        LEFT_MARGIN,
        10 * mm,
        "AI Evaluation Batch Report",
    )

    canvas.drawRightString(
        PAGE_WIDTH - RIGHT_MARGIN,
        10 * mm,
        f"Page {document.page}",
    )

    canvas.restoreState()


# --------------------------------------------------
# Main PDF generation function
# --------------------------------------------------

def generate_batch_pdf(batch: dict[str, Any]) -> bytes:
    """Generate a text-first PDF report for a saved evaluation batch.

    Expected batch structure:
        {
            "batch_id": "...",
            "created_at": "...",
            "source_name": "...",
            "summary": {...},
            "records": [...]
        }

    Returns:
        PDF document as bytes.
    """
    if not isinstance(batch, dict):
        raise TypeError("Batch must be a dictionary.")

    records = batch.get("records", [])

    if not isinstance(records, list):
        raise TypeError("Batch records must be a list.")

    summary = batch.get("summary", {})

    if not isinstance(summary, dict):
        summary = {}

    averages = summary.get("average_scores", {})

    if not isinstance(averages, dict):
        averages = {}

    verdict_counts = summary.get("verdict_counts", {})

    if not isinstance(verdict_counts, dict):
        verdict_counts = {}

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=RIGHT_MARGIN,
        leftMargin=LEFT_MARGIN,
        topMargin=TOP_MARGIN,
        bottomMargin=BOTTOM_MARGIN,
        title="AI Response Validation - Batch Evaluation Report",
        author="AI Response Validation System",
        subject="Batch evaluation results and hallucination analysis",
    )

    styles = _make_styles()
    story = []

    generated_at = datetime.now(timezone.utc).isoformat()

    source_name = batch.get("source_name", "CSV upload")
    batch_id = batch.get("batch_id", "Unavailable")

    # --------------------------------------------------
    # Report title
    # --------------------------------------------------

    story.append(
        _paragraph(
            "Batch Evaluation Report",
            styles["title"],
        )
    )

    story.append(
        _paragraph(
            "AI Response Validation System. Structured Quality Assessment.",
            styles["subtitle"],
        )
    )

    _add_label_value(
        story,
        "Report generated at",
        generated_at,
        styles,
    )

    # --------------------------------------------------
    # Report sections
    # --------------------------------------------------

    _add_batch_information(
        story,
        batch,
        styles,
    )

    _add_executive_summary(
        story,
        summary,
        records,
        verdict_counts,
        styles,
    )

    _add_verdict_distribution(
        story,
        verdict_counts,
        styles,
    )

    _add_average_scores(
        story,
        averages,
        styles,
    )

    _add_hallucination_summary(
        story,
        summary,
        styles,
    )

    story.append(PageBreak())
    _add_improvement_recommendations(
        story,
        summary,
        records,
        styles,
    )

    # --------------------------------------------------
    # Individual records
    # --------------------------------------------------

    story.append(PageBreak())

    _add_section(
        story,
        "7. Individual Record Evaluation Details",
        styles,
    )

    if not records:
        story.append(
            _paragraph(
                "No individual batch records were supplied.",
                styles["notice"],
            )
        )

    else:
        for position, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                story.append(
                    _paragraph(
                        f"Record {position} is invalid and could not be rendered.",
                        styles["notice"],
                    )
                )
                continue

            _add_individual_record(
                story,
                record,
                styles,
                position,
            )

            if position < len(records):
                story.append(Spacer(1, 12))

    # --------------------------------------------------
    # Final report note
    # --------------------------------------------------

    story.append(Spacer(1, 10))

    story.append(
        _paragraph(
            "Report note: This document reflects the evaluation results "
            "available in the saved batch at the time of report generation. "
            "Missing evaluation dimensions and unavailable evidence are not "
            "interpreted as zero scores.",
            styles["notice"],
        )
    )

    document.build(
        story,
        onFirstPage=_draw_page,
        onLaterPages=_draw_page,
    )

    pdf_bytes = buffer.getvalue()
    buffer.close()

    if not pdf_bytes.startswith(b"%PDF-"):
        raise RuntimeError(
            "PDF generation did not produce a valid PDF header."
        )

    return pdf_bytes
