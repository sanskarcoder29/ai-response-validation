from fastapi.testclient import TestClient

from backend.app import main, storage
from backend.app import evaluation_api as api


def configure_database(monkeypatch, tmp_path):
    monkeypatch.setattr(
        storage,
        "DB_PATH",
        tmp_path / "integration_test.db",
    )


def mock_evaluation(payload):
    return {
        "evaluation_status": "completed",
        "results": {
            "relevance": {"score": 9},
            "accuracy": {"score": 8},
            "hallucination": {"score": 9},
        },
        "agent_errors": {},
        "overall_score": None,
        "final_verdict": None,
        "notice": "Independent judge results.",
    }


def test_evaluation_endpoint_retrieves_and_persists_results(
    monkeypatch, tmp_path
):
    configure_database(monkeypatch, tmp_path)

    received = {}

    monkeypatch.setattr(
        api,
        "search_reference",
        lambda query, top_k: [{
            "text": "Plants use light energy to make sugars.",
            "metadata": {
                "chunk_id": "chunk-001",
                "dataset": "test",
                "record_id": "record-001",
                "chunk_index": 0,
            },
        }],
    )

    def fake_evaluation(payload):
        received.update(payload)
        return mock_evaluation(payload)

    monkeypatch.setattr(api, "run_evaluation", fake_evaluation)

    request = {
        "question": "How do plants make sugars?",
        "ai_response": "Plants use light energy.",
        "reference_answer": "Plants use light energy.",
    }

    with TestClient(main.app) as client:
        response = client.post("/evaluations", json=request)

        assert response.status_code == 201
        data = response.json()

        assert data["evaluation_status"] == "completed"
        assert data["results"]["relevance"]["score"] == 9
        assert data["overall_score"] is None
        assert data["final_verdict"] is None

        assert len(data["supporting_evidence"]) == 1
        assert data["supporting_evidence"][0]["evidence_id"] == (
            "KB-chunk-001"
        )

        assert received["supporting_evidence"][0]["text"].startswith(
            "Plants use light energy"
        )

        evaluation_id = data["evaluation_id"]
        saved = client.get(f"/evaluations/{evaluation_id}")

        assert saved.status_code == 200
        assert saved.json()["evaluation_status"] == "completed"
        assert saved.json()["submission_id"] == data["submission_id"]


def test_uploaded_source_document_is_used_as_evidence(
    monkeypatch, tmp_path
):
    configure_database(monkeypatch, tmp_path)

    received = {}

    def unexpected_retrieval(*args):
        raise AssertionError(
            "Knowledge retrieval should not run when a source document exists."
        )

    monkeypatch.setattr(
        api,
        "search_reference",
        unexpected_retrieval,
    )

    def fake_evaluation(payload):
        received.update(payload)
        return mock_evaluation(payload)

    monkeypatch.setattr(api, "run_evaluation", fake_evaluation)

    request = {
        "question": "What does the source say?",
        "ai_response": "The source describes plants.",
        "source_document": "Plants use sunlight for photosynthesis.",
    }

    with TestClient(main.app) as client:
        response = client.post("/evaluations", json=request)

    assert response.status_code == 201
    assert received["supporting_evidence"][0]["evidence_id"] == (
        "SOURCE-DOC-001"
    )
    assert received["supporting_evidence"][0]["text"] == (
        "Plants use sunlight for photosynthesis."
    )


def test_retrieval_failure_does_not_erase_evaluation(
    monkeypatch, tmp_path
):
    configure_database(monkeypatch, tmp_path)

    monkeypatch.setattr(
        api,
        "search_reference",
        lambda *args: (_ for _ in ()).throw(
            RuntimeError("Simulated retrieval failure")
        ),
    )
    monkeypatch.setattr(api, "run_evaluation", mock_evaluation)

    request = {
        "question": "What is a plant?",
        "ai_response": "A plant is a living organism.",
    }

    with TestClient(main.app) as client:
        response = client.post("/evaluations", json=request)

    assert response.status_code == 201
    assert response.json()["evaluation_status"] == "completed"
    assert response.json()["supporting_evidence"] == []
    assert response.json()["retrieval"]["status"] == "retrieval_failed"


def test_unknown_evaluation_returns_404(monkeypatch, tmp_path):
    configure_database(monkeypatch, tmp_path)

    with TestClient(main.app) as client:
        response = client.get("/evaluations/unknown-id")

    assert response.status_code == 404
