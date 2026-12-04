
import os
from pathlib import Path

import requests
import streamlit as st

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

evaluate_tab, saved_tab, batch_tab = st.tabs([
    "Evaluate Response",
    "Retrieve Saved Evaluation",
    "Batch Evaluation",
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

                st.session_state["m34_last_batch"] = {
                    "records": batch_records,
                    "summary": aggregate_batch_results(batch_records),
                    "source_name": uploaded_batch.name,
                }
                progress_text.success("Batch evaluation processing finished.")

    saved_batch = st.session_state.get("m34_last_batch")
    if isinstance(saved_batch, dict):
        batch_records = saved_batch.get("records", [])
        summary = saved_batch.get("summary", {})
        st.divider()
        st.subheader("Batch results")
        st.caption(f"Source file: {saved_batch.get('source_name', 'CSV upload')}")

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
