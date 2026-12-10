"""Milestone 4.3 offline end-to-end and system-validation tests.

These tests exercise the real FastAPI routes, orchestration, deterministic verdict,
SQLite persistence, batch aggregation, historical batch retrieval, and PDF export.
Judge functions and retrieval are deterministic fakes, so no external API is called.
"""
from __future__ import annotations

import csv
import io
import time

import pytest
from fastapi.testclient import TestClient

from backend.app import evaluation_api, main, orchestrator, storage
from backend.app.pdf_reports import generate_batch_pdf
from frontend.batch_utils import (
    aggregate_batch_results,
    batch_results_csv,
    batch_results_table,
    parse_batch_csv,
)


@pytest.fixture
def client_and_db(monkeypatch, tmp_path):
    """Give each API integration test an isolated real SQLite database."""
    db_path = tmp_path / "m4_3_e2e.sqlite3"
    monkeypatch.setattr(storage, "DB_PATH", db_path)
    with TestClient(main.app) as client:
        yield client, db_path


def _mock_judges(*, hallucination_score=8.0, fail_dimension=None, capture=None):
    outputs = {
        "relevance": {
            "score": 9.0,
            "evaluation_status": "completed",
            "reasoning": "The response directly addresses the question.",
            "issues": [],
        },
        "accuracy": {
            "score": 9.0,
            "evaluation_status": "completed",
            "reasoning": "The factual statement agrees with the supplied reference and evidence.",
            "claim_assessments": [
                {
                    "claim_id": "A1",
                    "claim": "Plants use light energy.",
                    "classification": "correct",
                    "reasoning": "Matches the reference answer.",
                }
            ],
            "issues": [],
        },
        "hallucination": {
            "score": hallucination_score,
            "evaluation_status": (
                "insufficient_evidence"
                if hallucination_score is None
                else "partially_assessable"
            ),
            "reasoning": "One claim is supported; another lacks supporting evidence.",
            "claim_assessments": [
                {
                    "claim_id": "H1",
                    "claim_text": "Plants use light energy.",
                    "classification": "supported",
                    "finding_types": [],
                    "reasoning": "Supported by the retrieved source.",
                    "evidence_ids": ["KB-plant-source-1"],
                },
                {
                    "claim_id": "H2",
                    "claim_text": "Plants produce blue sugar crystals.",
                    "classification": "insufficient_evidence",
                    "finding_types": ["unsupported"],
                    "reasoning": "No retrieved passage supports this claim.",
                    "evidence_ids": [],
                },
            ] if hallucination_score is not None else [],
            "hallucination_flags": [
                {
                    "claim_id": "H2",
                    "finding_type": "unsupported",
                    "reasoning": "No retrieved passage supports this claim.",
                    "evidence_ids": [],
                }
            ] if hallucination_score is not None else [],
            "issues": [],
        },
        "completeness": {
            "score": 8.0,
            "evaluation_status": "completed",
            "reasoning": "The core explanation is present but one requested detail is missing.",
            "missing_aspects": ["Explain where the chemical energy is stored."],
            "partially_addressed_aspects": [],
            "issues": ["One requested detail is missing."],
        },
    }

    evaluators = {}
    for dimension, output in outputs.items():
        def evaluate(payload, dimension=dimension, output=output):
            if capture is not None:
                capture[dimension] = dict(payload)
            if dimension == fail_dimension:
                raise RuntimeError(f"Simulated {dimension} judge outage")
            return dict(output)
        evaluators[dimension] = evaluate
    return evaluators


def _retrieved_evidence(query, top_k):
    assert query == "How do plants make sugars?"
    assert top_k == 3
    return [
        {
            "text": "Plants use light energy to convert water and carbon dioxide into sugars.",
            "metadata": {
                "chunk_id": "plant-source-1",
                "dataset": "m4_3_test",
                "record_id": "plant-001",
                "chunk_index": 0,
            },
        }
    ]


def _install_offline_pipeline(monkeypatch, *, hallucination_score=8.0, fail_dimension=None, capture=None):
    monkeypatch.setattr(evaluation_api, "search_reference", _retrieved_evidence)
    monkeypatch.setattr(
        orchestrator,
        "_default_evaluators",
        lambda: _mock_judges(
            hallucination_score=hallucination_score,
            fail_dimension=fail_dimension,
            capture=capture,
        ),
    )


def _request():
    return {
        "question": "How do plants make sugars?",
        "ai_response": "Plants use light energy. They also produce blue sugar crystals.",
        "reference_answer": "Plants use light energy to convert water and carbon dioxide into sugars.",
    }


def test_m4_3_single_evaluation_full_round_trip_to_database_dashboard_and_pdf(
    client_and_db, monkeypatch
):
    client, db_path = client_and_db
    captured_inputs = {}
    _install_offline_pipeline(monkeypatch, capture=captured_inputs)

    # Input -> mocked RAG retrieval -> four real orchestration slots -> real
    # weighted Verdict Agent -> real SQLite submission/evaluation persistence.
    response = client.post("/evaluations", json=_request())
    assert response.status_code == 201
    result = response.json()

    assert result["evaluation_status"] == "completed"
    assert result["final_verdict"] == "Pass"
    assert result["overall_score"] == 8.5
    assert result["verdict"]["score_coverage"] == 1.0
    assert set(result["results"]) == {
        "relevance", "accuracy", "hallucination", "completeness"
    }
    assert result["retrieval"]["status"] == "retrieved"
    assert result["supporting_evidence"][0]["evidence_id"] == "KB-plant-source-1"

    # Verify agent input isolation: reference answers reach accuracy/completeness,
    # but not relevance or hallucination; evidence reaches hallucination.
    assert "reference_answer" not in captured_inputs["relevance"]
    assert "reference_answer" in captured_inputs["accuracy"]
    assert "reference_answer" not in captured_inputs["hallucination"]
    assert "reference_answer" in captured_inputs["completeness"]
    assert captured_inputs["hallucination"]["supporting_evidence"][0]["evidence_id"] == "KB-plant-source-1"

    # Saved-evaluation retrieval must return the same verdict and judge scores.
    evaluation_id = result["evaluation_id"]
    retrieved = client.get(f"/evaluations/{evaluation_id}")
    assert retrieved.status_code == 200
    stored_result = retrieved.json()["evaluation"]
    assert retrieved.json()["submission_id"] == result["submission_id"]
    assert stored_result["final_verdict"] == result["final_verdict"]
    assert stored_result["overall_score"] == result["overall_score"]
    assert stored_result["results"] == result["results"]

    # Turn the persisted evaluation into a batch record and use the real
    # batch storage, aggregation, table/CSV exports and PDF generator.
    batch_record = {
        "row_number": 2,
        "status": "completed",
        "payload": _request(),
        "evaluation": result,
        "error": None,
    }
    summary = aggregate_batch_results([batch_record])
    assert summary["total_records"] == 1
    assert summary["completed_records"] == 1
    assert summary["verdict_counts"] == {"Pass": 1}
    assert summary["average_scores"]["relevance"] == 9.0
    assert summary["average_scores"]["accuracy"] == 9.0
    assert summary["average_scores"]["hallucination"] == 8.0
    assert summary["average_scores"]["completeness"] == 8.0
    assert summary["average_scores"]["overall_score"] == 8.5
    assert summary["assessable_hallucination_claims"] == 2
    assert summary["flagged_hallucination_claims"] == 1
    assert summary["hallucination_frequency"] == 0.5

    saved_batch = storage.save_batch_run("m4_3_single_e2e.csv", summary, [batch_record])
    loaded_batch = storage.get_batch_run(saved_batch["batch_id"])
    assert loaded_batch is not None
    assert loaded_batch["created_at"] == saved_batch["created_at"]
    assert loaded_batch["records"][0]["evaluation"]["evaluation_id"] == evaluation_id

    rows = batch_results_table(loaded_batch["records"])
    assert len(rows) == 1
    assert rows[0]["Verdict"] == "Pass"
    assert rows[0]["Accuracy"] == 9.0
    exported_csv = batch_results_csv(loaded_batch["records"])
    assert "evaluation_id" in exported_csv.splitlines()[0]
    assert evaluation_id in exported_csv

    pdf = generate_batch_pdf(loaded_batch)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000
    assert db_path.is_file()


def test_m4_3_retrieval_failure_and_missing_hallucination_evidence_never_become_pass(
    client_and_db, monkeypatch
):
    client, _ = client_and_db

    def fail_retrieval(*_args, **_kwargs):
        raise RuntimeError("simulated reference index outage")

    monkeypatch.setattr(evaluation_api, "search_reference", fail_retrieval)
    monkeypatch.setattr(
        orchestrator,
        "_default_evaluators",
        lambda: _mock_judges(hallucination_score=None),
    )

    response = client.post("/evaluations", json=_request())
    assert response.status_code == 201
    result = response.json()
    assert result["retrieval"]["status"] == "retrieval_failed"
    assert result["supporting_evidence"] == []
    assert result["results"]["hallucination"]["score"] is None
    assert result["verdict"]["score_coverage"] == 0.75
    assert result["final_verdict"] == "Needs Improvement"

    summary = aggregate_batch_results([{
        "row_number": 2,
        "status": "completed",
        "payload": _request(),
        "evaluation": result,
        "error": None,
    }])
    assert summary["average_scores"]["hallucination"] is None
    assert summary["hallucination_frequency"] is None
    assert summary["verdict_counts"] == {"Needs Improvement": 1}


def test_m4_3_agent_failure_is_isolated_and_persisted_as_partial_evaluation(
    client_and_db, monkeypatch
):
    client, _ = client_and_db
    _install_offline_pipeline(monkeypatch, fail_dimension="accuracy")

    response = client.post("/evaluations", json=_request())
    assert response.status_code == 201
    result = response.json()
    assert result["evaluation_status"] == "partial"
    assert "accuracy" not in result["results"]
    assert "accuracy" in result["agent_errors"]
    assert result["final_verdict"] == "Needs Improvement"
    assert result["verdict"]["score_coverage"] == 0.7

    saved = client.get(f"/evaluations/{result['evaluation_id']}")
    assert saved.status_code == 200
    assert saved.json()["evaluation"]["agent_errors"]["accuracy"].startswith("RuntimeError")


def test_m4_3_verdict_is_deterministic_for_repeated_identical_inputs(monkeypatch):
    evaluators = _mock_judges()
    monkeypatch.setattr(orchestrator, "_default_evaluators", lambda: evaluators)
    payload = {
        "question": "How do plants make sugars?",
        "ai_response": "Plants use light energy.",
        "reference_answer": "Plants use light energy.",
        "supporting_evidence": [{"evidence_id": "E1", "text": "Plants use light energy."}],
    }

    first = orchestrator.run_evaluation(payload)
    second = orchestrator.run_evaluation(payload)
    assert first["results"] == second["results"]
    assert first["overall_score"] == second["overall_score"]
    assert first["final_verdict"] == second["final_verdict"]
    assert first["verdict"]["reasoning_summary"] == second["verdict"]["reasoning_summary"]


@pytest.mark.parametrize("row_count", [1, 25, 50, 100])
def test_m4_3_batch_aggregation_and_exports_scale_to_configured_limit(row_count):
    """Exercise the configured batch sizes without network or judge calls."""
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["question", "ai_response", "reference_answer", "source_document"])
    for index in range(row_count):
        writer.writerow([
            f"Question {index + 1}: explain a concept?",
            f"Answer {index + 1} is a concise explanation.",
            f"Reference {index + 1} is available.",
            f"Supporting source {index + 1} is available.",
        ])

    parsed = parse_batch_csv(stream.getvalue())
    assert parsed["error"] is None
    assert parsed["total_rows"] == row_count
    assert parsed["valid_rows"] == row_count

    records = []
    for row in parsed["rows"]:
        idx = row["row_number"]
        evaluation = {
            "evaluation_id": f"eval-{idx}",
            "submission_id": f"sub-{idx}",
            "evaluation_status": "completed",
            "overall_score": 9.0,
            "final_verdict": "Pass",
            "results": {
                "relevance": {"score": 9.0},
                "accuracy": {"score": 9.0},
                "hallucination": {
                    "score": 9.0,
                    "claim_assessments": [
                        {"classification": "supported", "claim_id": f"C-{idx}"}
                    ],
                },
                "completeness": {"score": 9.0},
            },
        }
        records.append({
            "row_number": idx,
            "status": "completed",
            "payload": row["payload"],
            "evaluation": evaluation,
            "error": None,
        })

    started = time.perf_counter()
    summary = aggregate_batch_results(records)
    table = batch_results_table(records)
    exported = batch_results_csv(records)
    elapsed = time.perf_counter() - started

    assert summary["total_records"] == row_count
    assert summary["completed_records"] == row_count
    assert summary["verdict_counts"] == {"Pass": row_count}
    assert summary["average_scores"]["overall_score"] == 9.0
    assert summary["assessable_hallucination_claims"] == row_count
    assert summary["flagged_hallucination_claims"] == 0
    assert len(table) == row_count
    assert len(exported.splitlines()) == row_count + 1
    # Exercise the PDF export path at the configured maximum batch size.
    if row_count == 100:
        report = generate_batch_pdf({
            "batch_id": "m4-3-100-row-performance",
            "created_at": "2026-12-07T00:00:00+00:00",
            "source_name": "100_row_test.csv",
            "summary": summary,
            "records": records,
        })
        assert report.startswith(b"%PDF-")
        assert len(report) > 1000
    # A loose guard against accidental quadratic blow-ups in local aggregation.
    assert elapsed < 5.0


def test_m4_3_batch_csv_to_evaluations_storage_dashboard_and_report(
    client_and_db, monkeypatch
):
    client, _ = client_and_db
    # Same deterministic retrieval pipeline, generalized to both CSV questions.
    monkeypatch.setattr(
        evaluation_api,
        "search_reference",
        lambda query, top_k: [{
            "text": f"Retrieved source material relevant to: {query}",
            "metadata": {
                "chunk_id": "batch-source-1",
                "dataset": "m4_3_test",
                "record_id": "batch-001",
                "chunk_index": 0,
            },
        }],
    )
    monkeypatch.setattr(
        orchestrator,
        "_default_evaluators",
        lambda: _mock_judges(),
    )

    source_csv = (
        "question,ai_response,reference_answer\n"
        '"How do plants make sugars?","Plants use light energy.","Photosynthesis uses light energy."\n'
        ',"This row is intentionally invalid.","Reference"\n'
        '"What is photosynthesis?","It converts light energy into chemical energy.","Photosynthesis converts light energy."\n'
    )
    parsed = parse_batch_csv(source_csv)
    assert parsed["error"] is None
    assert parsed["total_rows"] == 3
    assert parsed["valid_rows"] == 2
    assert parsed["invalid_rows"] == 1

    batch_records = []
    for row in parsed["rows"]:
        if row["error"]:
            batch_records.append({
                "row_number": row["row_number"],
                "status": "invalid",
                "payload": row["payload"],
                "evaluation": None,
                "error": row["error"],
            })
            continue

        api_response = client.post("/evaluations", json=row["payload"])
        assert api_response.status_code == 201
        evaluation = api_response.json()
        batch_records.append({
            "row_number": row["row_number"],
            "status": evaluation["evaluation_status"],
            "payload": row["payload"],
            "evaluation": evaluation,
            "error": None,
        })

    summary = aggregate_batch_results(batch_records)
    assert summary["total_records"] == 3
    assert summary["completed_records"] == 2
    assert summary["invalid_records"] == 1
    assert summary["verdict_counts"] == {"Pass": 2}

    saved = storage.save_batch_run("m4_3_batch_e2e.csv", summary, batch_records)
    historical = storage.get_batch_run(saved["batch_id"])
    assert historical is not None
    assert len(historical["records"]) == 3
    assert [record["status"] for record in historical["records"]] == [
        "completed", "invalid", "completed"
    ]

    dashboard_rows = batch_results_table(historical["records"])
    assert len(dashboard_rows) == 3
    assert dashboard_rows[1]["Status"] == "invalid"
    assert dashboard_rows[0]["Verdict"] == "Pass"
    csv_export = batch_results_csv(historical["records"])
    assert len(csv_export.splitlines()) == 4

    report = generate_batch_pdf(historical)
    assert report.startswith(b"%PDF-")
    assert len(report) > 1000
