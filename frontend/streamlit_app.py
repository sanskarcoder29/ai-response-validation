import os
import re
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

from backend.app import storage
from backend.app.pdf_reports import generate_batch_pdf
from status_utils import evaluation_notice

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass


DEFAULT_API_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000",
).rstrip("/")


st.set_page_config(
    page_title="AI Response Validation",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# Professional visual styling
# --------------------------------------------------

st.markdown(
    """
    <style>
    .stApp {
        background-color: #F5F7FB;
    }

    .block-container {
        max-width: 1180px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    h1 {
        color: #172B4D;
        letter-spacing: -0.8px;
        font-weight: 750;
    }

    h2, h3 {
        color: #23395B;
    }

    div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #E3E9F2;
        border-radius: 12px;
        padding: 16px;
    }

    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"] {
        background-color: #2457B8;
        border: none;
        border-radius: 9px;
        min-height: 46px;
        font-weight: 600;
    }

    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button[kind="primary"]:hover {
        background-color: #17458F;
        color: white;
    }

    div[data-testid="stTextArea"] textarea {
        border-radius: 9px;
    }

    [data-testid="stSidebar"] {
        background-color: #EDF2FA;
    }

    .eyebrow {
        color: #2457B8;
        font-size: 12px;
        font-weight: 750;
        letter-spacing: 1.5px;
        margin-bottom: 8px;
    }

    .subtitle {
        color: #64748B;
        font-size: 15px;
        margin-top: -8px;
        margin-bottom: 24px;
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# API configuration
# --------------------------------------------------

st.sidebar.title("Configuration")
st.sidebar.caption("Evaluation service connection")

api_base_url = st.sidebar.text_input(
    "API base URL",
    value=DEFAULT_API_URL,
    help="Address of the running FastAPI backend.",
).strip().rstrip("/")

if not api_base_url.startswith(("http://", "https://")):
    st.sidebar.error("Enter a valid HTTP or HTTPS API URL.")
    st.stop()


def get_api_error(response):
    try:
        body = response.json()
        detail = (
            body.get("detail", body)
            if isinstance(body, dict)
            else body
        )
    except ValueError:
        detail = response.text[:1000]

    return f"HTTP {response.status_code}: {detail}"


def check_backend():
    try:
        response = requests.get(
            f"{api_base_url}/health",
            timeout=4,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        return False


if check_backend():
    st.sidebar.success("Backend connected")
else:
    st.sidebar.error("Backend unavailable")
    st.sidebar.caption(
        "Start the FastAPI server before submitting an evaluation."
    )

st.sidebar.divider()
st.sidebar.markdown("**Evaluation dimensions**")
st.sidebar.write("1. Relevance")
st.sidebar.write("2. Factual accuracy")
st.sidebar.write("3. Hallucination safety")
st.sidebar.write("4. Completeness")

st.sidebar.divider()
st.sidebar.caption(
    "Four judges assess relevance, factual accuracy, hallucination safety and completeness. "
    "The weighted verdict uses available scores; unavailable dimensions are not treated as zero."
)


# --------------------------------------------------
# General display helpers
# --------------------------------------------------

def pretty_label(value):
    return str(value).replace("_", " ").strip().capitalize()


def pdf_report_filename(source_name, batch_id=None):
    """Build a safe, distinct filename for a batch PDF report."""
    source = Path(str(source_name or "batch")).name
    stem = Path(source).stem or "batch"
    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_") or "batch"
    batch_suffix = str(batch_id or "session")[:8]
    return f"{safe_stem}_{batch_suffix}_evaluation_report.pdf"


def render_detail(label, value):
    if value is None:
        return

    if isinstance(value, dict):
        with st.expander(pretty_label(label), expanded=False):
            if not value:
                st.caption("No details available.")
            else:
                for key, item in value.items():
                    render_detail(key, item)

    elif isinstance(value, list):
        with st.expander(
            f"{pretty_label(label)} ({len(value)})",
            expanded=bool(value),
        ):
            if not value:
                st.caption("No items reported.")
            else:
                for index, item in enumerate(value, start=1):
                    if isinstance(item, dict):
                        with st.expander(
                            f"Item {index}",
                            expanded=index == 1,
                        ):
                            for key, nested in item.items():
                                render_detail(key, nested)
                    else:
                        st.write(f"{index}. {item}")

    else:
        st.markdown(f"**{pretty_label(label)}**")
        st.write(value)


# --------------------------------------------------
# Evaluation results display
# --------------------------------------------------

JUDGES = {
    "relevance": "Relevance Judge",
    "accuracy": "Accuracy Judge",
    "hallucination": "Hallucination Detection Judge",
    "completeness": "Completeness Judge",
}


def render_overall_verdict(result):
    """Render the deterministic four-dimension verdict when available."""
    verdict = result.get("verdict")
    if not isinstance(verdict, dict):
        verdict = {}

    overall_score = verdict.get("overall_score", result.get("overall_score"))
    final_verdict = verdict.get("final_verdict", result.get("final_verdict"))
    evaluation_status = verdict.get(
        "evaluation_status", result.get("evaluation_status", "unknown")
    )
    score_coverage = verdict.get("score_coverage")

    if isinstance(final_verdict, dict):
        final_verdict = final_verdict.get("value")
    verdict_label = (
        str(final_verdict).replace("_", " ").title()
        if final_verdict is not None else "Unavailable"
    )

    st.markdown("### Overall evaluation verdict")
    score_col, verdict_col, coverage_col = st.columns(3)

    if isinstance(overall_score, (int, float)) and not isinstance(overall_score, bool):
        score_col.metric("Weighted overall score", f"{overall_score:.2f} / 10")
    else:
        score_col.metric("Weighted overall score", "Unavailable")

    verdict_col.metric("Final verdict", verdict_label)

    if isinstance(score_coverage, (int, float)) and not isinstance(score_coverage, bool):
        coverage_value = score_coverage * 100 if 0 <= score_coverage <= 1 else score_coverage
        coverage_col.metric("Score coverage", f"{coverage_value:.0f}%")
    else:
        coverage_col.metric("Score coverage", "Unavailable")

    if verdict_label == "Pass":
        st.success("Overall verdict: Pass")
    elif verdict_label == "Fail":
        st.error("Overall verdict: Fail")
    elif verdict_label == "Needs Improvement":
        st.warning("Overall verdict: Needs Improvement")
    else:
        st.info("A combined verdict is not available for this evaluation.")

    if evaluation_status:
        st.caption(f"Verdict evaluation status: {evaluation_status}")

    reasoning = verdict.get("reasoning_summary")
    if reasoning:
        st.markdown("**Consolidated reasoning**")
        st.write(reasoning)

    critical_issues = verdict.get("critical_issues") or []
    if critical_issues:
        st.markdown("**Critical issues**")
        for issue in critical_issues:
            st.error(str(issue))

    major_issues = verdict.get("major_issues") or []
    if major_issues:
        st.markdown("**Major issues**")
        for issue in major_issues:
            st.warning(str(issue))

    dimension_scores = verdict.get("dimension_scores")
    if isinstance(dimension_scores, dict) and dimension_scores:
        with st.expander("Dimension score breakdown", expanded=False):
            for dimension, details in dimension_scores.items():
                render_detail(str(dimension).replace("_", " ").title(), details)

    weights = verdict.get("weights")
    if isinstance(weights, dict) and weights:
        with st.expander("Scoring weights and rubric", expanded=False):
            render_detail("Configured dimension weights", weights)
            if verdict.get("rubric_version"):
                st.caption(f"Rubric version: {verdict['rubric_version']}")


def render_evaluation(result, metadata=None):
    metadata = metadata or {}

    st.divider()
    st.subheader("Evaluation Results")

    evaluation_id = (
        metadata.get("evaluation_id")
        or result.get("evaluation_id")
    )

    submission_id = (
        metadata.get("submission_id")
        or result.get("submission_id")
    )

    if evaluation_id:
        st.caption(f"Evaluation ID: {evaluation_id}")

    if submission_id:
        st.caption(f"Submission ID: {submission_id}")

    status = result.get("evaluation_status", "unknown")
    notice_level, notice_message = evaluation_notice(result)
    if notice_level == 'success':
        st.success(notice_message)
    elif notice_level == 'error':
        st.error(notice_message)
    else:
        st.warning(notice_message)

    outputs = result.get("results", {})
    errors = result.get("agent_errors", {})

    st.markdown("### Evaluation scorecard")

    score_columns = st.columns(4)

    for column, key in zip(
        score_columns,
        JUDGES.keys(),
    ):
        output = outputs.get(key, {})
        score = output.get("score") if isinstance(output, dict) else None

        if isinstance(score, (int, float)) and not isinstance(score, bool):
            value = f"{score:g} / 10"
        else:
            value = "Unavailable"

        column.metric(
            JUDGES[key].replace(" Judge", ""),
            value,
        )

    st.markdown("### Individual judge assessments")

    tabs = st.tabs([
        "Relevance",
        "Accuracy",
        "Hallucination Safety",
        "Completeness",
    ])

    for tab, key in zip(tabs, JUDGES.keys()):
        with tab:
            output = outputs.get(key)

            if key in errors:
                st.error(
                    f"{JUDGES[key]} failed: {errors[key]}"
                )

            if not isinstance(output, dict):
                if key not in errors:
                    st.warning("No result was returned by this judge.")
                continue

            score = output.get("score")

            if isinstance(score, (int, float)) and not isinstance(score, bool):
                st.metric("Judge score", f"{score:g} / 10")

            for field, value in output.items():
                if field != "score":
                    render_detail(field, value)

    render_overall_verdict(result)

    st.markdown("### Supporting evidence")

    evidence = result.get("supporting_evidence", [])
    retrieval = result.get("retrieval", {})

    if retrieval:
        st.caption(
            "Evidence retrieval status: "
            + str(retrieval.get("status", "not specified"))
        )

    if evidence:
        for index, item in enumerate(evidence, start=1):
            if not isinstance(item, dict):
                continue

            evidence_id = item.get(
                "evidence_id",
                f"Evidence {index}",
            )

            with st.expander(
                f"{evidence_id} — Evidence passage {index}",
                expanded=index == 1,
            ):
                st.write(item.get("text", "No passage text available."))

    else:
        st.info(
            "No supporting evidence passages were attached to this evaluation."
        )

    if status in ("completed", "partial", "failed"):
        st.divider()
        st.info(
            "The evaluation includes relevance, factual accuracy, hallucination safety and completeness. "
            "The weighted score and final verdict are shown when available. "
            "Unavailable judge scores are reported without being treated as zero."
        )


# --------------------------------------------------
# Page header
# --------------------------------------------------

st.markdown(
    '<div class="eyebrow">AI QUALITY ASSURANCE</div>',
    unsafe_allow_html=True,
)

st.title("AI Response Validation")

st.markdown(
    '<div class="subtitle">'
    "Evaluate AI-generated responses for relevance, factual accuracy, "
    "hallucination safety and completeness, then receive a weighted quality verdict."
    "</div>",
    unsafe_allow_html=True,
)


# --------------------------------------------------
# Main application tabs
# --------------------------------------------------

evaluate_tab, saved_tab, batch_tab, dashboard_tab = st.tabs([
    "Evaluate Response",
    "Retrieve Saved Evaluation",
    "Batch Evaluation",
    "Batch Dashboard",
])


# --------------------------------------------------
# Tab 1: New evaluation
# --------------------------------------------------

with evaluate_tab:
    st.subheader("Evaluate an AI response")

    st.write(
        "Enter the original question and AI-generated response. "
        "Additional reference material is optional."
    )

    with st.form("evaluation_form"):
        question = st.text_area(
            "Original question",
            placeholder="Enter the question that was asked...",
            height=110,
            max_chars=5000,
            help="The original question supplied to the AI system.",
        )

        ai_response = st.text_area(
            "AI-generated response",
            placeholder="Paste the complete AI-generated response...",
            height=210,
            max_chars=20000,
            help="The response that needs to be evaluated.",
        )

        with st.expander(
            "Additional context (optional)",
            expanded=False,
        ):
            reference_answer = st.text_area(
                "Trusted reference answer",
                placeholder="Enter a trusted answer, if available...",
                height=120,
                max_chars=10000,
                help=(
                    "Used by the Accuracy Judge. "
                    "It is not treated as independent source evidence "
                    "by the Hallucination Judge."
                ),
            )

            source_document = st.text_area(
                "Source document or supporting material",
                placeholder="Paste relevant source material, if available...",
                height=160,
                max_chars=50000,
                help=(
                    "The supplied document will be used as candidate "
                    "supporting evidence."
                ),
            )

        submitted = st.form_submit_button(
            "Run Evaluation",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if not question.strip() or not ai_response.strip():
            st.error(
                "Both the original question and AI response are required."
            )

        else:
            payload = {
                "question": question.strip(),
                "ai_response": ai_response.strip(),
                "reference_answer": (
                    reference_answer.strip() or None
                ),
                "source_document": (
                    source_document.strip() or None
                ),
            }

            try:
                with st.spinner(
                    "Running independent evaluation agents. "
                    "Please keep this page open..."
                ):
                    response = requests.post(
                        f"{api_base_url}/evaluations",
                        json=payload,
                        timeout=(10, 300),
                    )

                    response.raise_for_status()
                    result = response.json()

                st.session_state["last_evaluation"] = result
                status = result.get("evaluation_status")
                notice_level, notice_message = evaluation_notice(result)
                if notice_level == 'success':
                    st.success(notice_message)
                elif notice_level == 'error':
                    st.error(notice_message)
                else:
                    st.warning(notice_message)

            except requests.Timeout:
                st.error(
                    "The evaluation request timed out. "
                    "Check the backend logs and saved evaluation records "
                    "before submitting again."
                )

            except requests.HTTPError:
                st.error(
                    "The backend returned an error: "
                    + get_api_error(response)
                )

            except requests.ConnectionError:
                st.error(
                    "Could not connect to the FastAPI backend. "
                    "Check that the backend server is running."
                )

            except (ValueError, requests.RequestException) as exc:
                st.error(f"Evaluation request failed: {exc}")

            except Exception as exc:
                st.error(
                    f"An unexpected error occurred: "
                    f"{type(exc).__name__}: {exc}"
                )

    if "last_evaluation" in st.session_state:
        render_evaluation(
            st.session_state["last_evaluation"]
        )


# --------------------------------------------------
# Tab 2: Retrieve a saved evaluation
# --------------------------------------------------

with saved_tab:
    st.subheader("Retrieve a saved evaluation")

    st.write(
        "Enter an evaluation ID to retrieve its saved results "
        "from the database."
    )

    with st.form("retrieve_evaluation_form"):
        evaluation_id_input = st.text_input(
            "Evaluation ID",
            placeholder="Paste your evaluation ID...",
        )

        retrieve_clicked = st.form_submit_button(
            "Retrieve Evaluation",
            type="primary",
        )

    if retrieve_clicked:
        if not evaluation_id_input.strip():
            st.error("Enter an evaluation ID.")
        else:
            try:
                with st.spinner("Retrieving saved evaluation..."):
                    response = requests.get(
                        (
                            f"{api_base_url}/evaluations/"
                            f"{evaluation_id_input.strip()}"
                        ),
                        timeout=(5, 30),
                    )

                    response.raise_for_status()
                    record = response.json()

                st.session_state["retrieved_evaluation"] = record
                st.success("Saved evaluation retrieved successfully.")

            except requests.HTTPError:
                st.error(
                    "Could not retrieve evaluation: "
                    + get_api_error(response)
                )

            except requests.ConnectionError:
                st.error("Could not connect to the FastAPI backend.")

            except requests.Timeout:
                st.error("The retrieval request timed out.")

            except Exception as exc:
                st.error(f"Retrieval failed: {exc}")

    if "retrieved_evaluation" in st.session_state:
        record = st.session_state["retrieved_evaluation"]

        evaluation = record.get("evaluation", record)

        render_evaluation(
            evaluation,
            metadata=record,
        )


# --------------------------------------------------
# Tab 3: Batch evaluation
# --------------------------------------------------

with batch_tab:
    from frontend.batch_utils import (
        aggregate_batch_results,
        batch_results_csv,
        batch_results_table,
        parse_batch_csv,
    )

    st.subheader("Batch evaluation")
    st.write(
        "Upload a UTF-8 CSV file to evaluate multiple AI responses. "
        "Each valid row is submitted through the existing evaluation API, "
        "so the four judges, evidence retrieval and SQLite persistence are reused."
    )
    st.caption(
        "Required columns: question, ai_response. Optional columns: "
        "reference_answer, source_document. Maximum: 100 data rows and 5 MB."
    )

    uploaded_batch = st.file_uploader(
        "Upload evaluation CSV",
        type=["csv"],
        key="m34_batch_csv_upload",
        max_upload_size=5,
    )

    parsed_batch = None
    if uploaded_batch is not None:
        parsed_batch = parse_batch_csv(uploaded_batch.getvalue())

        if parsed_batch.get("error"):
            st.error(parsed_batch["error"])
        else:
            valid_rows = [
                row for row in parsed_batch["rows"] if row.get("error") is None
            ]
            invalid_rows = [
                row for row in parsed_batch["rows"] if row.get("error") is not None
            ]
            st.write(
                f"CSV rows: {parsed_batch['total_rows']} | "
                f"Valid: {len(valid_rows)} | Invalid: {len(invalid_rows)}"
            )

            if invalid_rows:
                with st.expander("Inspect CSV rows that need correction"):
                    for row in invalid_rows:
                        st.write(f"Row {row['row_number']}: {row['error']}")

            st.warning(
                "Each valid row triggers a live evaluation through all four judges "
                "and may consume Gemini API quota. Check your available quota before "
                "starting. Rows are processed sequentially."
            )

            run_batch = st.button(
                "Run Batch Evaluation",
                type="primary",
                disabled=not valid_rows,
                key="m34_run_batch",
            )

            if run_batch:
                row_lookup = {}
                progress = st.progress(0.0, text="Preparing batch...")
                progress_text = st.empty()
                total_valid = len(valid_rows)

                for position, row in enumerate(valid_rows, start=1):
                    row_number = row["row_number"]
                    progress_text.write(
                        f"Evaluating CSV row {row_number} "
                        f"({position} of {total_valid})..."
                    )
                    try:
                        response = requests.post(
                            f"{api_base_url}/evaluations",
                            json=row["payload"],
                            timeout=(5, 180),
                        )
                        response.raise_for_status()
                        evaluation = response.json()
                        if not isinstance(evaluation, dict):
                            raise ValueError("API returned a non-object JSON response.")
                        row_lookup[row_number] = {
                            "row_number": row_number,
                            "status": evaluation.get("evaluation_status", "failed"),
                            "payload": row["payload"],
                            "evaluation": evaluation,
                            "error": None,
                        }
                    except requests.RequestException as exc:
                        detail = str(exc)
                        response_obj = getattr(exc, "response", None)
                        if response_obj is not None:
                            try:
                                detail = str(response_obj.json().get("detail", detail))
                            except (ValueError, AttributeError):
                                detail = response_obj.text[:500] or detail
                        row_lookup[row_number] = {
                            "row_number": row_number,
                            "status": "error",
                            "payload": row["payload"],
                            "evaluation": None,
                            "error": detail,
                        }
                    except (ValueError, TypeError) as exc:
                        row_lookup[row_number] = {
                            "row_number": row_number,
                            "status": "error",
                            "payload": row["payload"],
                            "evaluation": None,
                            "error": f"Invalid API response: {exc}",
                        }
                    except Exception as exc:
                        # Isolate unexpected row-level errors and continue the batch.
                        row_lookup[row_number] = {
                            "row_number": row_number,
                            "status": "error",
                            "payload": row["payload"],
                            "evaluation": None,
                            "error": (
                                f"Unexpected row error: {type(exc).__name__}: {exc}"
                            ),
                        }

                    progress.progress(
                        position / total_valid,
                        text=f"Processed {position} of {total_valid} valid rows",
                    )

                batch_records = []
                for row in parsed_batch["rows"]:
                    if row.get("error") is not None:
                        batch_records.append({
                            "row_number": row["row_number"],
                            "status": "invalid",
                            "payload": row["payload"],
                            "evaluation": None,
                            "error": row["error"],
                        })
                    else:
                        batch_records.append(row_lookup[row["row_number"]])

                # Calculate the final batch summary once and persist the batch.
                batch_summary = aggregate_batch_results(batch_records)
                batch_id = None
                persistence_error = None

                try:
                    saved_batch = storage.save_batch_run(
                        source_name=uploaded_batch.name,
                        summary=batch_summary,
                        records=batch_records,
                    )
                    batch_id = saved_batch["batch_id"]
                    batch_created_at = (
                        saved_batch.get("created_at")
                        if isinstance(saved_batch, dict)
                        else None
                    )

                    # The storage save result may return only the batch ID.
                    # Retrieve the persisted batch metadata so the current-session
                    # PDF can include the same creation timestamp as historical PDFs.
                    if not batch_created_at and batch_id:
                        try:
                            persisted_batch = storage.get_batch_run(batch_id)
                            if isinstance(persisted_batch, dict):
                                batch_created_at = persisted_batch.get("created_at")
                        except Exception:
                            # The batch remains usable even if metadata lookup fails.
                            batch_created_at = None
                except Exception as exc:
                    # Keep the in-session results available even if database
                    # persistence fails. The warning is shown below.
                    persistence_error = (
                        f"{type(exc).__name__}: {exc}"
                    )

                st.session_state["m34_last_batch"] = {
                    "batch_id": batch_id,
                    "created_at": batch_created_at if batch_id else None,
                    "records": batch_records,
                    "summary": batch_summary,
                    "source_name": uploaded_batch.name,
                    "persistence_error": persistence_error,
                }

                if batch_id:
                    progress_text.success(
                        "Batch evaluation finished and saved to historical records."
                    )
                else:
                    progress_text.warning(
                        "Batch evaluation finished, but historical storage failed: "
                        f"{persistence_error}"
                    )

    saved_batch = st.session_state.get("m34_last_batch")
    if isinstance(saved_batch, dict):
        batch_records = saved_batch.get("records", [])
        summary = saved_batch.get("summary", {})
        st.divider()
        st.subheader("Batch results")
        st.caption(f"Source file: {saved_batch.get('source_name', 'CSV upload')}")

        if saved_batch.get("batch_id"):
            st.caption(f"Saved batch ID: {saved_batch['batch_id']}")

        if saved_batch.get("persistence_error"):
            st.warning(
                "These results are available only in the current session because "
                "saving the historical batch failed: "
                f"{saved_batch['persistence_error']}"
            )

        metric_columns = st.columns(4)
        metric_columns[0].metric("Total rows", summary.get("total_records", 0))
        metric_columns[1].metric("Completed", summary.get("completed_records", 0))
        metric_columns[2].metric("Partial", summary.get("partial_records", 0))
        metric_columns[3].metric(
            "Failed / invalid",
            summary.get("failed_records", 0) + summary.get("invalid_records", 0),
        )

        st.markdown("#### Average numerical scores")
        averages = summary.get("average_scores", {})
        score_columns = st.columns(5)
        for column, key, label in zip(
            score_columns,
            ("relevance", "accuracy", "hallucination", "completeness", "overall_score"),
            ("Relevance", "Accuracy", "Hallucination", "Completeness", "Overall"),
        ):
            value = averages.get(key)
            column.metric(
                label,
                f"{value:.2f}" if isinstance(value, (int, float)) else "Unavailable",
            )

        st.markdown("#### Verdict counts")
        verdict_counts = summary.get("verdict_counts", {})
        if verdict_counts:
            for verdict, count in sorted(verdict_counts.items()):
                st.write(f"{verdict}: {count}")
        else:
            st.write("No final verdicts were available.")

        claim_total = summary.get("assessable_hallucination_claims", 0)
        flagged_total = summary.get("flagged_hallucination_claims", 0)
        frequency = summary.get("hallucination_frequency")
        if frequency is None:
            st.write("Hallucination frequency: unavailable (no assessable claims).")
        else:
            st.write(
                f"Hallucination frequency: {frequency:.1%} "
                f"({flagged_total} flagged of {claim_total} assessable claims)."
            )

        st.markdown("#### Results overview")
        overview_rows = batch_results_table(batch_records)
        if overview_rows:
            st.table(overview_rows)
        else:
            st.write("No batch records are available.")

        st.markdown("#### Individual record details")
        for record in batch_records:
            row_number = record.get("row_number", "?")
            evaluation = record.get("evaluation")
            with st.expander(
                f"CSV row {row_number} — {record.get('status', 'unknown')}"
            ):
                if record.get("error"):
                    st.error(record["error"])
                payload = record.get("payload")
                if isinstance(payload, dict) and payload.get("question"):
                    st.write("Question:")
                    st.write(payload["question"])
                if isinstance(evaluation, dict):
                    st.write(f"Evaluation ID: {evaluation.get('evaluation_id', 'Unavailable')}")
                    st.write(f"Submission ID: {evaluation.get('submission_id', 'Unavailable')}")
                    st.write(f"Evaluation status: {evaluation.get('evaluation_status', 'unknown')}")
                    st.write(f"Final verdict: {evaluation.get('final_verdict', 'Unavailable')}")
                    st.write(f"Overall score: {evaluation.get('overall_score', 'Unavailable')}")
                    for top_level_key in (
                        "reasoning_summary",
                        "supporting_evidence",
                        "evidence",
                        "retrieval",
                        "critical_issues",
                        "major_issues",
                        "score_coverage",
                    ):
                        top_level_value = evaluation.get(top_level_key)
                        if top_level_value is not None:
                            st.write(f"{top_level_key.replace('_', ' ').title()}:")
                            st.write(top_level_value)

                    judge_results = evaluation.get("results", {})
                    if isinstance(judge_results, dict):
                        for dimension in ("relevance", "accuracy", "hallucination", "completeness"):
                            detail = judge_results.get(dimension)
                            if isinstance(detail, dict):
                                st.markdown(f"**{dimension.title()}**")
                                score = detail.get("score")
                                st.write(
                                    f"Score: {score if score is not None else 'Unavailable'}"
                                )
                                for detail_key in (
                                    "reasoning",
                                    "issues",
                                    "claim_assessments",
                                    "findings",
                                    "supporting_evidence",
                                    "evidence",
                                    "evidence_used",
                                    "requirement_assessments",
                                    "addressed_aspects",
                                    "partially_addressed_aspects",
                                    "missing_aspects",
                                    "omissions",
                                    "hallucination_flags",
                                    "flags",
                                ):
                                    if detail.get(detail_key):
                                        st.write(f"{detail_key.replace('_', ' ').title()}:")
                                        st.write(detail[detail_key])

        st.download_button(
            "Download batch results CSV",
            data=batch_results_csv(batch_records),
            file_name="ai_response_batch_results.csv",
            mime="text/csv",
            key="m34_download_batch_results",
        )

        # Generate a PDF from the current in-session batch. This also works
        # when database persistence failed, because the records remain in memory.
        try:
            batch_pdf = generate_batch_pdf(
                {
                    "batch_id": saved_batch.get("batch_id"),
                    "created_at": saved_batch.get("created_at"),
                    "source_name": saved_batch.get("source_name", "CSV upload"),
                    "summary": summary,
                    "records": batch_records,
                }
            )
            st.download_button(
                "Download batch evaluation PDF",
                data=batch_pdf,
                file_name=pdf_report_filename(
                    saved_batch.get("source_name"),
                    saved_batch.get("batch_id"),
                ),
                mime="application/pdf",
                key="m34_download_batch_pdf",
            )
        except Exception as exc:
            st.error(
                "Could not generate the batch PDF report: "
                f"{type(exc).__name__}: {exc}"
            )


# --------------------------------------------------
# Tab 4: Historical batch dashboard
# --------------------------------------------------

with dashboard_tab:
    from collections import defaultdict

    from frontend.batch_utils import (
        aggregate_batch_results,
        batch_results_csv,
        dashboard_completeness_summary,
        dashboard_dimension_distribution,
        dashboard_issue_summary,
        dashboard_records_csv,
        dashboard_records_table,
        filter_dashboard_records,
    )

    st.subheader("Unified Evaluation Dashboard")
    st.write(
        "Explore saved single-response and batch evaluations together. "
        "All statistics are calculated from structured SQLite evaluation records."
    )

    try:
        dashboard_records = storage.get_dashboard_records(
            evaluation_limit=10000,
            batch_limit=500,
        )
    except Exception as exc:
        dashboard_records = []
        st.error(
            "Could not retrieve unified evaluation history from SQLite: "
            f"{type(exc).__name__}: {exc}"
        )

    if not dashboard_records:
        st.info(
            "No saved evaluation records are available yet. Run a single or batch "
            "evaluation to populate this dashboard."
        )
    else:
        batch_lookup = {}
        for record in dashboard_records:
            batch_id = record.get("batch_id")
            if batch_id:
                batch_lookup.setdefault(
                    batch_id,
                    {
                        "source_name": record.get("source_name") or "CSV upload",
                        "created_at": record.get("created_at") or "",
                    },
                )

        statuses = sorted({
            str(
                (record.get("evaluation") or {}).get("evaluation_status")
                or record.get("status")
                or "unknown"
            ).lower()
            for record in dashboard_records
        })
        batch_options = ["All"] + list(batch_lookup.keys())
        verdict_options = [
            "All", "Pass", "Needs Improvement", "Fail", "Unavailable"
        ]
        source_options = ["All", "single", "batch"]
        status_options = ["All"] + statuses

        st.markdown("### Dashboard filters")
        filter_columns = st.columns(3)
        selected_source = filter_columns[0].selectbox(
            "Evaluation source",
            options=source_options,
            format_func=lambda value: {
                "All": "All sources",
                "single": "Single evaluations",
                "batch": "Batch evaluations",
            }.get(value, value),
            key="m43_dashboard_source_filter",
        )
        selected_verdict = filter_columns[1].selectbox(
            "Final verdict",
            options=verdict_options,
            key="m43_dashboard_verdict_filter",
        )
        selected_status = filter_columns[2].selectbox(
            "Evaluation status",
            options=status_options,
            key="m43_dashboard_status_filter",
        )

        second_filter_columns = st.columns(2)
        selected_batch = second_filter_columns[0].selectbox(
            "Evaluation batch",
            options=batch_options,
            format_func=lambda value: (
                "All batches" if value == "All" else
                f"{batch_lookup[value]['source_name']} | "
                f"{str(batch_lookup[value]['created_at'])[:19]} | {value[:8]}"
            ),
            key="m43_dashboard_batch_filter",
        )
        selected_score_range = second_filter_columns[1].slider(
            "Weighted overall score range",
            min_value=0.0,
            max_value=10.0,
            value=(0.0, 10.0),
            step=0.5,
            help=(
                "When narrowed, records without an available weighted score "
                "are excluded from the score-range result."
            ),
            key="m43_dashboard_score_filter",
        )

        filtered_records = filter_dashboard_records(
            dashboard_records,
            verdict=selected_verdict,
            min_score=selected_score_range[0],
            max_score=selected_score_range[1],
            source_type=selected_source,
            batch_id=selected_batch,
            evaluation_status=selected_status,
        )
        evaluated_records = [
            record for record in filtered_records
            if isinstance(record.get("evaluation"), dict)
        ]
        summary = aggregate_batch_results(filtered_records)
        verdict_counts = summary.get("verdict_counts", {})
        known_verdict_count = sum(verdict_counts.values())

        def _verdict_count(name):
            return sum(
                count for label, count in verdict_counts.items()
                if str(label).strip().lower() == name.lower()
            )

        pass_count = _verdict_count("Pass")
        improvement_count = _verdict_count("Needs Improvement")
        fail_count = _verdict_count("Fail")
        pass_rate = pass_count / known_verdict_count if known_verdict_count else None
        fail_rate = fail_count / known_verdict_count if known_verdict_count else None
        improvement_rate = (
            improvement_count / known_verdict_count
            if known_verdict_count else None
        )

        st.divider()
        st.markdown("### Combined evaluation statistics")
        overview_columns = st.columns(5)
        overview_columns[0].metric("Evaluation records", len(evaluated_records))
        overview_columns[1].metric("Pass", pass_count)
        overview_columns[2].metric("Needs Improvement", improvement_count)
        overview_columns[3].metric("Fail", fail_count)
        overview_columns[4].metric(
            "Rows without evaluation",
            len(filtered_records) - len(evaluated_records),
        )

        rate_columns = st.columns(3)
        rate_columns[0].metric(
            "Pass rate",
            f"{pass_rate:.1%}" if pass_rate is not None else "Unavailable",
        )
        rate_columns[1].metric(
            "Needs Improvement rate",
            f"{improvement_rate:.1%}" if improvement_rate is not None else "Unavailable",
        )
        rate_columns[2].metric(
            "Fail rate",
            f"{fail_rate:.1%}" if fail_rate is not None else "Unavailable",
        )
        if known_verdict_count:
            st.caption(
                f"Verdict percentages use {known_verdict_count} records with an "
                "available final verdict. Partial evaluations remain included "
                "when the Verdict Agent returned a verdict."
            )
        else:
            st.info("Verdict rates are unavailable because no final verdicts are present.")

        status_columns = st.columns(4)
        status_columns[0].metric("Completed", summary.get("completed_records", 0))
        status_columns[1].metric("Partial", summary.get("partial_records", 0))
        status_columns[2].metric("Failed", summary.get("failed_records", 0))
        status_columns[3].metric("Invalid", summary.get("invalid_records", 0))

        st.markdown("### Average dimension scores")
        averages = summary.get("average_scores", {})
        dimension_columns = st.columns(5)
        for column, key, label in zip(
            dimension_columns,
            ("relevance", "accuracy", "hallucination", "completeness", "overall_score"),
            ("Relevance", "Accuracy", "Hallucination safety", "Completeness", "Overall"),
        ):
            value = averages.get(key)
            column.metric(
                label,
                f"{value:.2f} / 10"
                if isinstance(value, (int, float)) and not isinstance(value, bool)
                else "Unavailable",
            )

        hallucination_frequency = summary.get("hallucination_frequency")
        hallucination_columns = st.columns(3)
        hallucination_columns[0].metric(
            "Assessable claims",
            summary.get("assessable_hallucination_claims", 0),
        )
        hallucination_columns[1].metric(
            "Flagged claims",
            summary.get("flagged_hallucination_claims", 0),
        )
        hallucination_columns[2].metric(
            "Unsupported / contradicted frequency",
            f"{hallucination_frequency:.1%}"
            if hallucination_frequency is not None else "Unavailable",
        )
        st.caption(
            "Frequency is flagged claims divided by assessable claims. Records "
            "without assessable claims are excluded; unavailable is not zero."
        )

        st.markdown("### Individual dimension score distributions")
        distribution_rows = dashboard_dimension_distribution(filtered_records)
        if distribution_rows:
            distribution_frame = pd.DataFrame(distribution_rows)
            distribution_pivot = distribution_frame.pivot(
                index="Score range",
                columns="Dimension",
                values="Responses",
            ).fillna(0)
            st.bar_chart(distribution_pivot)
            st.dataframe(
                distribution_frame,
                use_container_width=True,
                hide_index=True,
            )
            st.caption(
                "Score bands count numerical judge scores. Missing dimension "
                "scores are excluded rather than assigned to the zero band."
            )
        else:
            st.info("No numerical dimension scores are available for these filters.")

        st.markdown("### Completeness and missing-information analysis")
        completeness_summary = dashboard_completeness_summary(filtered_records)
        completeness_columns = st.columns(3)
        completeness_columns[0].metric(
            "Responses with missing / partial aspects",
            completeness_summary["responses_with_gaps"],
        )
        completeness_columns[1].metric(
            "Missing aspects",
            completeness_summary["missing_aspect_count"],
        )
        completeness_columns[2].metric(
            "Partially addressed aspects",
            completeness_summary["partially_addressed_count"],
        )
        if completeness_summary["top_gaps"]:
            st.dataframe(
                completeness_summary["top_gaps"],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No explicit missing or partially addressed aspects were reported.")

        st.markdown("### Most frequent evaluation issues")
        issue_summary = dashboard_issue_summary(filtered_records)
        issue_columns = st.columns(4)
        issue_columns[0].metric("Low accuracy responses", issue_summary["low_accuracy_responses"])
        issue_columns[1].metric("Low relevance responses", issue_summary["low_relevance_responses"])
        issue_columns[2].metric("Incomplete responses", issue_summary["incomplete_responses"])
        issue_columns[3].metric("Responses with flagged claims", issue_summary["responses_with_flagged_claims"])
        st.caption(
            f"Flagged claim count across these records: {issue_summary['flagged_claims']}. "
            "Low accuracy / relevance uses scores below 5/10; low completeness "
            "uses explicit gaps or a score below 8/10."
        )
        if issue_summary["common_issues"]:
            st.dataframe(
                issue_summary["common_issues"],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No recurring textual judge issues were reported.")

        st.markdown("### Quality trends over time")
        trend_groups = defaultdict(list)
        trend_metadata = {}
        for record in filtered_records:
            if record.get("source_type") == "batch" and record.get("batch_id"):
                group_key = "batch:" + str(record["batch_id"])
                label = (
                    f"{record.get('source_name') or 'CSV upload'} | "
                    f"{str(record.get('created_at') or '')[:19]}"
                )
            else:
                group_key = "single:" + str(record.get("record_id"))
                label = (
                    f"Single evaluation | {str(record.get('created_at') or '')[:19]} | "
                    f"{str(record.get('record_id') or '')[:8]}"
                )
            trend_groups[group_key].append(record)
            trend_metadata[group_key] = label

        trend_rows = []
        for group_key, group_records in trend_groups.items():
            group_summary = aggregate_batch_results(group_records)
            group_averages = group_summary.get("average_scores", {})
            group_verdicts = group_summary.get("verdict_counts", {})
            trend_rows.append({
                "Run / evaluation": trend_metadata[group_key],
                "Relevance": group_averages.get("relevance"),
                "Accuracy": group_averages.get("accuracy"),
                "Hallucination safety": group_averages.get("hallucination"),
                "Completeness": group_averages.get("completeness"),
                "Overall": group_averages.get("overall_score"),
                "Pass": group_verdicts.get("Pass", 0),
                "Needs Improvement": group_verdicts.get("Needs Improvement", 0),
                "Fail": group_verdicts.get("Fail", 0),
            })

        if trend_rows:
            trend_frame = pd.DataFrame(trend_rows)
            score_trend_columns = [
                "Relevance", "Accuracy", "Hallucination safety", "Completeness", "Overall"
            ]
            st.line_chart(
                trend_frame.set_index("Run / evaluation")[score_trend_columns]
            )
            st.bar_chart(
                trend_frame.set_index("Run / evaluation")[
                    ["Pass", "Needs Improvement", "Fail"]
                ]
            )
            st.dataframe(
                trend_frame,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No trend data is available for the selected filters.")

        st.markdown("### Evaluation records and drill-down")
        search_text = st.text_input(
            "Search question, verdict, source or evaluation ID",
            key="m43_dashboard_search",
        ).strip().casefold()
        searchable_records = filtered_records
        if search_text:
            searchable_records = [
                record for record in filtered_records
                if search_text in " ".join([
                    str((record.get("payload") or {}).get("question", "")),
                    str(record.get("source_name") or ""),
                    str(record.get("record_id") or ""),
                    str((record.get("evaluation") or {}).get("final_verdict", "")),
                ]).casefold()
            ]

        record_rows = dashboard_records_table(searchable_records)
        if record_rows:
            st.dataframe(
                record_rows,
                use_container_width=True,
                hide_index=True,
            )
            record_ids = [str(record.get("record_id")) for record in searchable_records]
            record_lookup = {
                str(record.get("record_id")): record
                for record in searchable_records
            }
            selected_record_id = st.selectbox(
                "Inspect an individual evaluation",
                options=record_ids,
                format_func=lambda record_id: (
                    f"{record_lookup[record_id].get('source_label', 'Evaluation')} | "
                    f"{record_lookup[record_id].get('record_id', '')[:12]} | "
                    f"{str((record_lookup[record_id].get('evaluation') or {}).get('final_verdict') or 'Unavailable')}"
                ),
                key="m43_dashboard_record_selector",
            )
            selected_record = record_lookup[selected_record_id]
            if isinstance(selected_record.get("evaluation"), dict):
                render_evaluation(selected_record["evaluation"], metadata={
                    "evaluation_id": selected_record_id,
                    "submission_id": (selected_record["evaluation"].get("submission_id")),
                })
            else:
                st.warning(
                    "This batch row has no saved evaluation object. "
                    f"Processing status: {selected_record.get('status', 'unknown')}"
                )
                st.write(selected_record.get("error") or "No row-level error details were saved.")
                st.write((selected_record.get("payload") or {}).get("question", ""))
        else:
            st.info("No records match the current search and dashboard filters.")

        st.download_button(
            "Download filtered dashboard records CSV",
            data=dashboard_records_csv(filtered_records),
            file_name="ai_response_unified_dashboard_records.csv",
            mime="text/csv",
            key="m43_download_unified_dashboard_csv",
        )

    st.divider()
    st.markdown("### Saved batch report export")
    st.write(
        "Select a saved batch to review its original batch summary and export "
        "the corresponding CSV or PDF report."
    )
    try:
        batch_history = storage.get_batch_runs(limit=100)
    except Exception as exc:
        batch_history = []
        st.error(
            "Could not retrieve saved batch history: "
            f"{type(exc).__name__}: {exc}"
        )

    if not batch_history:
        st.info("No saved batch runs are available for batch report export.")
    else:
        batch_details = {}
        for batch_item in batch_history:
            try:
                detail = storage.get_batch_run(batch_item["batch_id"])
            except Exception as exc:
                st.warning(
                    f"Could not load batch {batch_item['batch_id']}: "
                    f"{type(exc).__name__}: {exc}"
                )
                continue
            if detail is not None:
                batch_details[detail["batch_id"]] = detail

        if batch_details:
            batch_ids = list(batch_details.keys())
            selected_batch_id = st.selectbox(
                "Select a saved batch for report export",
                options=batch_ids,
                format_func=lambda batch_id: (
                    f"{batch_details[batch_id].get('source_name', 'CSV upload')} | "
                    f"{str(batch_details[batch_id].get('created_at', ''))[:19]} | "
                    f"{batch_id[:8]}"
                ),
                key="m43_saved_batch_report_selector",
            )
            selected_batch_detail = batch_details[selected_batch_id]
            st.caption(f"Batch ID: {selected_batch_id}")
            st.caption(f"Source file: {selected_batch_detail.get('source_name', 'CSV upload')}")
            st.caption(f"Created at: {selected_batch_detail.get('created_at', 'Unavailable')}")
            selected_batch_records = selected_batch_detail.get("records", [])
            selected_batch_rows = batch_results_table(selected_batch_records)
            if selected_batch_rows:
                st.dataframe(
                    selected_batch_rows,
                    use_container_width=True,
                    hide_index=True,
                )
            st.download_button(
                "Download selected batch CSV",
                data=batch_results_csv(selected_batch_records),
                file_name=f"{Path(selected_batch_detail.get('source_name') or 'batch').stem}_{selected_batch_id[:8]}_results.csv",
                mime="text/csv",
                key=f"m43_download_batch_csv_{selected_batch_id}",
            )
            try:
                selected_batch_pdf = generate_batch_pdf(selected_batch_detail)
                st.download_button(
                    "Download selected batch PDF report",
                    data=selected_batch_pdf,
                    file_name=pdf_report_filename(
                        selected_batch_detail.get("source_name"),
                        selected_batch_id,
                    ),
                    mime="application/pdf",
                    key=f"m43_download_batch_pdf_{selected_batch_id}",
                )
            except Exception as exc:
                st.error(
                    "Could not generate the selected batch PDF report: "
                    f"{type(exc).__name__}: {exc}"
                )


# Footer
# --------------------------------------------------

st.divider()

st.caption(
    "AI Response Validation | Independent evaluation, "
    "transparent evidence and structured results."
)

st.caption(
    "Live evaluation invokes the configured judge agents. "
    "Google Gemini API usage may apply."
)