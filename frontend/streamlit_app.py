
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

st.sidebar.divider()
st.sidebar.caption(
    "Each evaluation dimension is reported independently. "
    "No arbitrary combined score is calculated."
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
}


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

    score_columns = st.columns(3)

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
            "Relevance, accuracy and hallucination safety remain "
            "separate evaluation dimensions. No overall score "
            "or final verdict is generated."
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
    "Evaluate AI-generated responses for relevance, factual accuracy "
    "and hallucination safety using independent AI judges."
    "</div>",
    unsafe_allow_html=True,
)


# --------------------------------------------------
# Main application tabs
# --------------------------------------------------

evaluate_tab, saved_tab = st.tabs([
    "Evaluate Response",
    "Retrieve Saved Evaluation",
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
