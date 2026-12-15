
"""SQLite persistence layer for submissions, evaluations, and batch runs."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "submissions.db"


class _PostgresConnection:
    """Small compatibility adapter for the existing qmark-style SQL calls."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    @staticmethod
    def _sql(statement: str) -> str:
        # storage.py uses SQLite-style qmark placeholders. The statements in
        # this module contain no literal question marks, so this translation is
        # safe for the current query set.
        return statement.replace("?", "%s")

    def execute(self, statement: str, parameters: tuple[Any, ...] = ()) -> Any:
        return self._connection.execute(self._sql(statement), parameters)

    def executemany(
        self,
        statement: str,
        parameters: Any,
    ) -> Any:
        return self._connection.cursor().executemany(
            self._sql(statement),
            parameters,
        )

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()


@contextmanager
def _connect() -> Iterator[Any]:
    """Provide a transaction-managed PostgreSQL or local SQLite connection.

    Set DATABASE_URL to a PostgreSQL URL in hosted environments. When it is
    absent, local development and the existing SQLite tests keep using the
    original data/submissions.db file.
    """
    database_url = os.getenv("DATABASE_URL", "").strip()

    if database_url:
        if not database_url.startswith(("postgresql://", "postgres://")):
            raise RuntimeError(
                "DATABASE_URL must be a PostgreSQL connection URL."
            )
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL storage requires psycopg. Install the project requirements."
            ) from exc

        if database_url.startswith("postgres://"):
            database_url = "postgresql://" + database_url[len("postgres://"):]

        raw_connection = psycopg.connect(
            database_url,
            row_factory=dict_row,
            connect_timeout=10,
        )
        connection = _PostgresConnection(raw_connection)
    else:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        sqlite_connection = sqlite3.connect(DB_PATH)
        sqlite_connection.row_factory = sqlite3.Row
        sqlite_connection.execute("PRAGMA foreign_keys = ON")
        connection = sqlite_connection

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    """Create all application tables and indexes if they do not exist."""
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
            CREATE TABLE IF NOT EXISTS batch_runs (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                source_name TEXT NOT NULL,
                summary_json TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS batch_run_items (
                batch_id TEXT NOT NULL,
                row_number INTEGER NOT NULL,
                status TEXT NOT NULL,
                submission_id TEXT,
                evaluation_id TEXT,
                error TEXT,
                payload_json TEXT,
                evaluation_json TEXT,
                PRIMARY KEY (batch_id, row_number),
                FOREIGN KEY (batch_id)
                    REFERENCES batch_runs(id)
                    ON DELETE CASCADE
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_batch_runs_created_at
            ON batch_runs(created_at)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_batch_items_evaluation_id
            ON batch_run_items(evaluation_id)
            """
        )


def save_submission(payload: dict[str, Any]) -> dict[str, str]:
    """Save an evaluation submission."""
    submission_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO submissions (id, created_at, payload_json)
            VALUES (?, ?, ?)
            """,
            (
                submission_id,
                created_at,
                json.dumps(payload, ensure_ascii=False),
            ),
        )

    return {
        "submission_id": submission_id,
        "created_at": created_at,
    }


def save_evaluation(
    submission_id: str,
    result: dict[str, Any],
) -> dict[str, str]:
    """Save an evaluation result associated with a submission."""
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
    """Retrieve a saved evaluation by its ID."""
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


def save_batch_run(
    source_name: str,
    summary: dict[str, Any],
    records: list[dict[str, Any]],
) -> dict[str, str]:
    """Persist a completed batch and all its individual records."""
    if not isinstance(summary, dict):
        raise TypeError("Batch summary must be a dictionary.")

    if not isinstance(records, list):
        raise TypeError("Batch records must be a list.")

    initialize_database()

    batch_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO batch_runs
            (id, created_at, source_name, summary_json)
            VALUES (?, ?, ?, ?)
            """,
            (
                batch_id,
                created_at,
                str(source_name or "CSV upload"),
                json.dumps(summary, ensure_ascii=False),
            ),
        )

        for position, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                raise TypeError(
                    "Every batch record must be a dictionary."
                )

            evaluation = record.get("evaluation")
            if not isinstance(evaluation, dict):
                evaluation = None

            submission_id = (
                evaluation.get("submission_id")
                if evaluation else None
            )
            evaluation_id = (
                evaluation.get("evaluation_id")
                if evaluation else None
            )

            submission_id = (
                str(submission_id) if submission_id else None
            )
            evaluation_id = (
                str(evaluation_id) if evaluation_id else None
            )

            # Confirm that both references point to an existing
            # submission and its associated evaluation.
            references_exist = False

            if submission_id and evaluation_id:
                reference = connection.execute(
                    """
                    SELECT e.id
                    FROM evaluations AS e
                    INNER JOIN submissions AS s
                        ON s.id = e.submission_id
                    WHERE e.id = ?
                      AND e.submission_id = ?
                    """,
                    (evaluation_id, submission_id),
                ).fetchone()

                references_exist = reference is not None

            if references_exist:
                # Reuse existing database records instead of
                # duplicating their question and evaluation data.
                payload_json = None
                evaluation_json = None
            else:
                # Preserve information for invalid, failed, or
                # unlinked records so batch history remains complete.
                payload = record.get("payload")

                payload_json = json.dumps(
                    payload if isinstance(payload, dict) else {},
                    ensure_ascii=False,
                )

                evaluation_json = (
                    json.dumps(evaluation, ensure_ascii=False)
                    if evaluation is not None
                    else None
                )

            row_number = int(record.get("row_number", position))

            connection.execute(
                """
                INSERT INTO batch_run_items (
                    batch_id,
                    row_number,
                    status,
                    submission_id,
                    evaluation_id,
                    error,
                    payload_json,
                    evaluation_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    row_number,
                    str(record.get("status", "unknown")),
                    submission_id,
                    evaluation_id,
                    (
                        str(record.get("error"))
                        if record.get("error") is not None
                        else None
                    ),
                    payload_json,
                    evaluation_json,
                ),
            )

    return {
        "batch_id": batch_id,
        "created_at": created_at,
    }


def get_batch_runs(limit: int = 100) -> list[dict[str, Any]]:
    """Retrieve recent batch summaries."""
    limit = max(1, min(int(limit), 500))

    initialize_database()

    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT
                b.id,
                b.created_at,
                b.source_name,
                b.summary_json,
                COUNT(i.row_number) AS record_count
            FROM batch_runs AS b
            LEFT JOIN batch_run_items AS i
                ON i.batch_id = b.id
            GROUP BY
                b.id,
                b.created_at,
                b.source_name,
                b.summary_json
            ORDER BY b.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        {
            "batch_id": row["id"],
            "created_at": row["created_at"],
            "source_name": row["source_name"],
            "summary": json.loads(row["summary_json"]),
            "record_count": row["record_count"],
        }
        for row in rows
    ]


def get_batch_run(batch_id: str) -> dict[str, Any] | None:
    """Retrieve a batch and reconstruct all its individual records."""
    initialize_database()

    with _connect() as connection:
        batch = connection.execute(
            """
            SELECT *
            FROM batch_runs
            WHERE id = ?
            """,
            (batch_id,),
        ).fetchone()

        if batch is None:
            return None

        rows = connection.execute(
            """
            SELECT
                i.*,
                s.payload_json AS submission_payload_json,
                e.status AS saved_evaluation_status,
                e.created_at AS evaluation_created_at,
                e.result_json AS saved_result_json
            FROM batch_run_items AS i
            LEFT JOIN submissions AS s
                ON s.id = i.submission_id
            LEFT JOIN evaluations AS e
                ON e.id = i.evaluation_id
               AND e.submission_id = i.submission_id
            WHERE i.batch_id = ?
            ORDER BY i.row_number
            """,
            (batch_id,),
        ).fetchall()

    records = []

    for row in rows:
        # Prefer the fallback payload when one was saved.
        # Otherwise, retrieve it through the submission reference.
        if row["payload_json"] is not None:
            payload = json.loads(row["payload_json"])
        elif row["submission_payload_json"] is not None:
            payload = json.loads(row["submission_payload_json"])
        else:
            payload = {}

        # Prefer fallback evaluation data when present.
        # Otherwise, retrieve the existing saved evaluation.
        if row["evaluation_json"] is not None:
            evaluation = json.loads(row["evaluation_json"])
        elif row["saved_result_json"] is not None:
            evaluation = json.loads(row["saved_result_json"])
        else:
            evaluation = None

        if isinstance(evaluation, dict):
            if row["submission_id"]:
                evaluation.setdefault(
                    "submission_id",
                    row["submission_id"],
                )

            if row["evaluation_id"]:
                evaluation.setdefault(
                    "evaluation_id",
                    row["evaluation_id"],
                )

            evaluation.setdefault(
                "evaluation_status",
                row["saved_evaluation_status"] or row["status"],
            )

            if row["evaluation_created_at"]:
                evaluation.setdefault(
                    "evaluation_created_at",
                    row["evaluation_created_at"],
                )

        records.append(
            {
                "row_number": row["row_number"],
                "status": row["status"],
                "payload": payload,
                "evaluation": evaluation,
                "error": row["error"],
            }
        )

    return {
        "batch_id": batch["id"],
        "created_at": batch["created_at"],
        "source_name": batch["source_name"],
        "summary": json.loads(batch["summary_json"]),
        "records": records,
    }



def get_dashboard_records(
    evaluation_limit: int = 10000,
    batch_limit: int = 500,
) -> list[dict[str, Any]]:
    """Return a unified, deduplicated view of single and batch evaluations.

    Canonical evaluation rows are returned once. Batch metadata is attached
    when an evaluation is linked to a batch. Batch rows without a canonical
    evaluation (invalid CSV rows and request failures) remain visible.
    """
    evaluation_limit = max(1, min(int(evaluation_limit), 50000))
    batch_limit = max(1, min(int(batch_limit), 5000))
    initialize_database()

    with _connect() as connection:
        evaluation_rows = connection.execute(
            """
            SELECT
                e.id AS evaluation_id,
                e.submission_id,
                e.created_at AS evaluation_created_at,
                e.status AS evaluation_status,
                e.result_json,
                s.created_at AS submission_created_at,
                s.payload_json AS submission_payload_json
            FROM evaluations AS e
            LEFT JOIN submissions AS s ON s.id = e.submission_id
            ORDER BY e.created_at DESC, e.id DESC
            LIMIT ?
            """,
            (evaluation_limit,),
        ).fetchall()

        batches = connection.execute(
            """
            SELECT id, created_at, source_name
            FROM batch_runs
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (batch_limit,),
        ).fetchall()

        batch_ids = [row["id"] for row in batches]
        batch_items = []
        if batch_ids:
            placeholders = ",".join("?" for _ in batch_ids)
            batch_items = connection.execute(
                f"""
                SELECT
                    i.batch_id, i.row_number, i.status, i.submission_id,
                    i.evaluation_id, i.error, i.payload_json,
                    i.evaluation_json, b.created_at AS batch_created_at,
                    b.source_name
                FROM batch_run_items AS i
                INNER JOIN batch_runs AS b ON b.id = i.batch_id
                WHERE i.batch_id IN ({placeholders})
                ORDER BY b.created_at DESC, i.row_number
                """,
                tuple(batch_ids),
            ).fetchall()

    batch_link_by_evaluation: dict[str, dict[str, Any]] = {}
    for row in batch_items:
        evaluation_id = row["evaluation_id"]
        if evaluation_id:
            batch_link_by_evaluation.setdefault(
                str(evaluation_id),
                {
                    "batch_id": row["batch_id"],
                    "batch_created_at": row["batch_created_at"],
                    "source_name": row["source_name"],
                    "row_number": row["row_number"],
                    "payload_json": row["payload_json"],
                },
            )

    evaluation_ids = {str(row["evaluation_id"]) for row in evaluation_rows}
    dashboard_records: list[dict[str, Any]] = []

    for row in evaluation_rows:
        evaluation_id = str(row["evaluation_id"])
        evaluation = json.loads(row["result_json"])
        if not isinstance(evaluation, dict):
            evaluation = {}

        evaluation.setdefault("evaluation_id", evaluation_id)
        evaluation.setdefault("submission_id", row["submission_id"])
        evaluation.setdefault("evaluation_status", row["evaluation_status"])
        evaluation.setdefault("evaluation_created_at", row["evaluation_created_at"])

        batch_link = batch_link_by_evaluation.get(evaluation_id)
        payload = (
            json.loads(row["submission_payload_json"])
            if row["submission_payload_json"]
            else {}
        )
        if not payload and batch_link and batch_link.get("payload_json"):
            payload = json.loads(batch_link["payload_json"])

        if batch_link:
            source_type = "batch"
            source_label = "Batch evaluation"
            batch_id = batch_link["batch_id"]
            source_name = batch_link["source_name"]
            row_number = batch_link["row_number"]
            created_at = row["evaluation_created_at"] or batch_link["batch_created_at"]
        else:
            source_type = "single"
            source_label = "Single evaluation"
            batch_id = None
            source_name = None
            row_number = None
            created_at = row["evaluation_created_at"] or row["submission_created_at"]

        dashboard_records.append(
            {
                "record_id": evaluation_id,
                "record_type": source_type,
                "source_type": source_type,
                "source_label": source_label,
                "batch_id": batch_id,
                "source_name": source_name,
                "created_at": created_at,
                "row_number": row_number,
                "status": row["evaluation_status"] or evaluation.get("evaluation_status", "unknown"),
                "payload": payload,
                "evaluation": evaluation,
                "error": None,
            }
        )

    # Add only batch items that do not already have a canonical evaluation
    # row. This keeps invalid and failed records visible without duplicating
    # successful batch evaluations.
    for row in batch_items:
        evaluation_id = row["evaluation_id"]
        if evaluation_id and str(evaluation_id) in evaluation_ids:
            continue

        payload = json.loads(row["payload_json"]) if row["payload_json"] else {}
        evaluation = json.loads(row["evaluation_json"]) if row["evaluation_json"] else None
        dashboard_records.append(
            {
                "record_id": (
                    str(evaluation_id)
                    if evaluation_id
                    else f"{row['batch_id']}:{row['row_number']}"
                ),
                "record_type": "batch",
                "source_type": "batch",
                "source_label": "Batch evaluation",
                "batch_id": row["batch_id"],
                "source_name": row["source_name"],
                "created_at": row["batch_created_at"],
                "row_number": row["row_number"],
                "status": row["status"],
                "payload": payload,
                "evaluation": evaluation,
                "error": row["error"],
            }
        )

    dashboard_records.sort(
        key=lambda item: str(item.get("created_at") or ""),
        reverse=True,
    )
    return dashboard_records
