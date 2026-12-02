"""Small SQLite persistence layer for evaluation submissions."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "submissions.db"


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS submissions (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )


def save_submission(payload: dict[str, Any]) -> dict[str, str]:
    submission_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    with _connect() as connection:
        connection.execute(
            "INSERT INTO submissions (id, created_at, payload_json) VALUES (?, ?, ?)",
            (submission_id, created_at, json.dumps(payload, ensure_ascii=False)),
        )
    return {"submission_id": submission_id, "created_at": created_at}


def save_evaluation(
    submission_id: str,
    result: dict[str, Any],
) -> dict[str, str]:
    evaluation_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                id TEXT PRIMARY KEY,
                submission_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO evaluations
            (id, submission_id, created_at, status, result_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                evaluation_id,
                submission_id,
                created_at,
                result.get("evaluation_status", "unknown"),
                json.dumps(result, ensure_ascii=False),
            ),
        )

    return {
        "evaluation_id": evaluation_id,
        "created_at": created_at,
    }


def get_evaluation(evaluation_id: str) -> dict[str, Any] | None:
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                id TEXT PRIMARY KEY,
                submission_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        row = connection.execute(
            "SELECT * FROM evaluations WHERE id = ?",
            (evaluation_id,),
        ).fetchone()

    if row is None:
        return None

    return {
        "evaluation_id": row["id"],
        "submission_id": row["submission_id"],
        "created_at": row["created_at"],
        "evaluation_status": row["status"],
        "evaluation": json.loads(row["result_json"]),
    }
