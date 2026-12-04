from fastapi import APIRouter, HTTPException

from backend.app.schemas import EvaluationSubmission
from backend.app import storage
from backend.app.orchestrator import run_evaluation
from backend.app.knowledge_base import search_reference


router = APIRouter(tags=["Evaluations"])


def _prepare_evidence(payload):
    source_document = payload.get("source_document")

    if isinstance(source_document, str) and source_document.strip():
        evidence = [{
            "evidence_id": "SOURCE-DOC-001",
            "text": source_document.strip(),
        }]
        return evidence, {
            "status": "provided_source_document",
            "match_count": 1,
        }

    try:
        matches = search_reference(payload["question"], 3)
    except Exception as exc:
        return [], {
            "status": "retrieval_failed",
            "match_count": 0,
            "error": f"{type(exc).__name__}: {exc}",
        }

    evidence = []
    used_ids = set()

    for index, match in enumerate(matches or [], start=1):
        if not isinstance(match, dict):
            continue

        text = match.get("text")
        if not isinstance(text, str) or not text.strip():
            continue

        metadata = match.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}

        raw_id = metadata.get("chunk_id")
        if not raw_id:
            raw_id = (
                f"{metadata.get('dataset', 'KB')}-"
                f"{metadata.get('record_id', index)}-"
                f"{metadata.get('chunk_index', index)}"
            )

        evidence_id = "KB-" + str(raw_id).strip().replace(" ", "-")

        if evidence_id in used_ids:
            evidence_id = f"{evidence_id}-{index}"

        used_ids.add(evidence_id)

        evidence.append({
            "evidence_id": evidence_id,
            "text": text.strip(),
        })

    return evidence, {
        "status": "retrieved" if evidence else "no_matches",
        "match_count": len(evidence),
    }


@router.post("/evaluations", status_code=201)
def create_evaluation(submission: EvaluationSubmission):
    payload = submission.model_dump(mode="python")

    evidence, retrieval = _prepare_evidence(payload)
    payload["supporting_evidence"] = evidence

    # Save the original submission and its evaluation input.
    saved_submission = storage.save_submission(payload)

    try:
        result = run_evaluation(payload)
    except Exception as exc:
        result = {
            "evaluation_status": "failed",
            "results": {},
            "agent_errors": {
                "orchestrator": f"{type(exc).__name__}: {exc}"
            },
            "overall_score": None,
            "final_verdict": None,
            "notice": "Evaluation orchestration failed.",
        }

    # Preserve evidence and retrieval status with the saved evaluation.
    persisted_result = {
        **result,
        "supporting_evidence": evidence,
        "retrieval": retrieval,
    }

    saved_evaluation = storage.save_evaluation(
        saved_submission["submission_id"],
        persisted_result,
    )

    return {
        "submission_id": saved_submission["submission_id"],
        "evaluation_id": saved_evaluation["evaluation_id"],
        "submission_created_at": saved_submission["created_at"],
        "evaluation_created_at": saved_evaluation["created_at"],
        **persisted_result,
    }


@router.get("/evaluations/{evaluation_id}")
def retrieve_evaluation(evaluation_id: str):
    result = storage.get_evaluation(evaluation_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Evaluation not found.",
        )

    return result
