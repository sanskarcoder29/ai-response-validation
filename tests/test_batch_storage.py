
import pytest

from backend.app import storage


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    """Use a temporary SQLite database for every test."""
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_submissions.db")

    storage.initialize_database()
    return storage.DB_PATH


def test_initialize_database_creates_batch_tables(isolated_database):
    with storage._connect() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

    assert "submissions" in tables
    assert "evaluations" in tables
    assert "batch_runs" in tables
    assert "batch_run_items" in tables


def test_initialize_database_preserves_existing_records(isolated_database):
    submission = storage.save_submission({
        "question": "What is artificial intelligence?",
        "ai_response": "AI is a field of computer science.",
    })

    evaluation = storage.save_evaluation(
        submission["submission_id"],
        {
            "evaluation_status": "completed",
            "overall_score": 9.0,
        },
    )

    storage.initialize_database()

    retrieved = storage.get_evaluation(evaluation["evaluation_id"])

    assert retrieved is not None
    assert retrieved["submission_id"] == submission["submission_id"]
    assert retrieved["evaluation"]["overall_score"] == 9.0


def test_save_and_retrieve_batch_with_existing_references(isolated_database):
    submission = storage.save_submission({
        "question": "What is machine learning?",
        "ai_response": "Machine learning is a subset of AI.",
    })

    evaluation_result = {
        "evaluation_status": "completed",
        "overall_score": 9.0,
        "final_verdict": "Pass",
        "results": {
            "relevance": {"score": 9},
            "accuracy": {"score": 9},
            "hallucination": {"score": 10},
            "completeness": {"score": 8},
        },
    }

    saved_evaluation = storage.save_evaluation(
        submission["submission_id"],
        evaluation_result,
    )

    record = {
        "row_number": 2,
        "status": "completed",
        "payload": {
            "question": "What is machine learning?",
            "ai_response": "Machine learning is a subset of AI.",
        },
        "evaluation": {
            **evaluation_result,
            "submission_id": submission["submission_id"],
            "evaluation_id": saved_evaluation["evaluation_id"],
        },
        "error": None,
    }

    summary = {
        "total_records": 1,
        "completed_records": 1,
        "average_scores": {
            "overall_score": 9.0,
        },
    }

    saved_batch = storage.save_batch_run(
        "test_batch.csv",
        summary,
        [record],
    )

    retrieved = storage.get_batch_run(saved_batch["batch_id"])

    assert retrieved is not None
    assert retrieved["source_name"] == "test_batch.csv"
    assert retrieved["summary"]["total_records"] == 1
    assert len(retrieved["records"]) == 1

    restored_record = retrieved["records"][0]

    assert restored_record["status"] == "completed"
    assert restored_record["payload"]["question"] == (
        "What is machine learning?"
    )
    assert restored_record["evaluation"]["overall_score"] == 9.0
    assert (
        restored_record["evaluation"]["submission_id"]
        == submission["submission_id"]
    )
    assert (
        restored_record["evaluation"]["evaluation_id"]
        == saved_evaluation["evaluation_id"]
    )


def test_failed_and_invalid_records_preserve_fallback_data(isolated_database):
    records = [
        {
            "row_number": 2,
            "status": "error",
            "payload": {
                "question": "What is AI?",
                "ai_response": "An answer.",
            },
            "evaluation": None,
            "error": "Connection timed out",
        },
        {
            "row_number": 3,
            "status": "invalid",
            "payload": {
                "question": "What is ML?",
                "ai_response": "",
            },
            "evaluation": None,
            "error": "Blank AI response",
        },
    ]

    saved = storage.save_batch_run(
        "failed_rows.csv",
        {"total_records": 2, "failed_records": 1, "invalid_records": 1},
        records,
    )

    retrieved = storage.get_batch_run(saved["batch_id"])

    assert retrieved is not None
    assert len(retrieved["records"]) == 2

    first = retrieved["records"][0]
    second = retrieved["records"][1]

    assert first["status"] == "error"
    assert first["error"] == "Connection timed out"
    assert first["payload"]["question"] == "What is AI?"

    assert second["status"] == "invalid"
    assert second["error"] == "Blank AI response"
    assert second["payload"]["question"] == "What is ML?"


def test_unresolved_references_preserve_fallback_evaluation(isolated_database):
    record = {
        "row_number": 2,
        "status": "completed",
        "payload": {
            "question": "What is Python?",
            "ai_response": "Python is a programming language.",
        },
        "evaluation": {
            "submission_id": "missing-submission",
            "evaluation_id": "missing-evaluation",
            "evaluation_status": "completed",
            "overall_score": 8.5,
            "final_verdict": "Pass",
        },
        "error": None,
    }

    saved = storage.save_batch_run(
        "fallback.csv",
        {"total_records": 1},
        [record],
    )

    retrieved = storage.get_batch_run(saved["batch_id"])
    restored = retrieved["records"][0]

    assert restored["payload"]["question"] == "What is Python?"
    assert restored["evaluation"]["overall_score"] == 8.5
    assert restored["evaluation"]["evaluation_id"] == "missing-evaluation"


def test_get_batch_runs_returns_summaries_and_record_counts(isolated_database):
    first = storage.save_batch_run(
        "first.csv",
        {"total_records": 2},
        [
            {"row_number": 2, "status": "invalid", "evaluation": None},
            {"row_number": 3, "status": "invalid", "evaluation": None},
        ],
    )

    second = storage.save_batch_run(
        "second.csv",
        {"total_records": 1},
        [
            {"row_number": 2, "status": "invalid", "evaluation": None},
        ],
    )

    batches = storage.get_batch_runs()

    assert len(batches) == 2

    by_id = {batch["batch_id"]: batch for batch in batches}

    assert by_id[first["batch_id"]]["record_count"] == 2
    assert by_id[first["batch_id"]]["source_name"] == "first.csv"

    assert by_id[second["batch_id"]]["record_count"] == 1
    assert by_id[second["batch_id"]]["summary"]["total_records"] == 1


def test_get_batch_run_returns_none_for_unknown_id(isolated_database):
    assert storage.get_batch_run("unknown-batch-id") is None


def test_invalid_record_rolls_back_entire_batch(isolated_database):
    records = [
        {
            "row_number": 2,
            "status": "invalid",
            "evaluation": None,
        },
        "this is not a valid record",
    ]

    with pytest.raises(TypeError):
        storage.save_batch_run(
            "rollback.csv",
            {"total_records": 2},
            records,
        )

    assert storage.get_batch_runs() == []


def test_get_dashboard_records_combines_single_batch_and_failed_rows(isolated_database):
    # A standalone single evaluation.
    single_submission = storage.save_submission({
        "question": "What is photosynthesis?",
        "ai_response": "Plants use light energy.",
    })
    single_result = {
        "evaluation_status": "completed",
        "overall_score": 9.5,
        "final_verdict": "Pass",
        "results": {"relevance": {"score": 10}},
    }
    single_evaluation = storage.save_evaluation(
        single_submission["submission_id"], single_result
    )

    # A batch evaluation linked to canonical submission/evaluation rows.
    batch_submission = storage.save_submission({
        "question": "What is chlorophyll?",
        "ai_response": "A green pigment.",
    })
    batch_result = {
        "evaluation_status": "partial",
        "overall_score": 6.0,
        "final_verdict": "Needs Improvement",
        "results": {"accuracy": {"score": 6}},
    }
    batch_evaluation = storage.save_evaluation(
        batch_submission["submission_id"], batch_result
    )
    batch = storage.save_batch_run(
        "plants.csv",
        {"total_records": 2},
        [
            {
                "row_number": 2,
                "status": "partial",
                "payload": {"question": "What is chlorophyll?"},
                "evaluation": {
                    **batch_result,
                    "submission_id": batch_submission["submission_id"],
                    "evaluation_id": batch_evaluation["evaluation_id"],
                },
            },
            {
                "row_number": 3,
                "status": "invalid",
                "payload": {"question": "A blank response?"},
                "evaluation": None,
                "error": "AI response is blank.",
            },
        ],
    )

    records = storage.get_dashboard_records()
    by_id = {record["record_id"]: record for record in records}

    assert len(records) == 3
    assert single_evaluation["evaluation_id"] in by_id
    assert batch_evaluation["evaluation_id"] in by_id
    assert by_id[single_evaluation["evaluation_id"]]["source_type"] == "single"
    assert by_id[batch_evaluation["evaluation_id"]]["source_type"] == "batch"
    assert by_id[batch_evaluation["evaluation_id"]]["batch_id"] == batch["batch_id"]
    invalid = next(record for record in records if record["status"] == "invalid")
    assert invalid["error"] == "AI response is blank."
    assert invalid["payload"]["question"] == "A blank response?"
