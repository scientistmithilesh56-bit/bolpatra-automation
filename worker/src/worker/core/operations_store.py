import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from worker.core.default_sources import DEFAULT_SOURCES


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_database_path() -> Path:
    if os.getenv("OPERATIONS_DB_PATH"):
        return Path(os.environ["OPERATIONS_DB_PATH"])
    if os.getenv("INSIDE_DOCKER", "").lower() == "true":
        return Path("/data/operations.sqlite3")
    return Path("data/operations.sqlite3")


class OperationsStore:
    def __init__(self, database_path: Path | str | None = None):
        self.database_path = Path(database_path or default_database_path())
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    label TEXT NOT NULL UNIQUE,
                    base_url TEXT NOT NULL,
                    scrapper_function TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    schedule_time TEXT NOT NULL DEFAULT '05:00',
                    schedule_days TEXT NOT NULL DEFAULT '[0,1,2,3,4,5,6]',
                    max_retries INTEGER NOT NULL DEFAULT 2,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scrape_runs (
                    id TEXT PRIMARY KEY,
                    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                    processing_date TEXT NOT NULL,
                    trigger_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    pdf_path TEXT,
                    sha256 TEXT,
                    duplicate_of TEXT,
                    error_message TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_scrape_runs_date_status
                    ON scrape_runs(processing_date, status);
                CREATE INDEX IF NOT EXISTS idx_scrape_runs_source_date
                    ON scrape_runs(source_id, processing_date);

                CREATE TABLE IF NOT EXISTS source_health (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                    checked_at TEXT NOT NULL,
                    is_healthy INTEGER NOT NULL,
                    status_code INTEGER,
                    latency_ms INTEGER,
                    error_message TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_source_health_source_checked
                    ON source_health(source_id, checked_at);

                CREATE TABLE IF NOT EXISTS model_usage (
                    id TEXT PRIMARY KEY,
                    task TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    estimated_cost REAL NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            source_count = connection.execute(
                "SELECT COUNT(*) FROM sources"
            ).fetchone()[0]
            if source_count == 0:
                now = utc_now()
                connection.executemany(
                    """
                    INSERT INTO sources (
                        id, label, base_url, scrapper_function, enabled,
                        schedule_time, schedule_days, max_retries,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            source["id"],
                            source["label"],
                            source["base_url"],
                            source["scrapper_function"],
                            int(source["enabled"]),
                            source["schedule_time"],
                            json.dumps(source["schedule_days"]),
                            source["max_retries"],
                            now,
                            now,
                        )
                        for source in DEFAULT_SOURCES
                    ],
                )

    @staticmethod
    def _source(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        source = dict(row)
        source["enabled"] = bool(source["enabled"])
        source["schedule_days"] = json.loads(source["schedule_days"])
        return source

    @staticmethod
    def _run(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def list_sources(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM sources ORDER BY label COLLATE NOCASE"
            ).fetchall()
        return [self._source(row) for row in rows]

    def get_source(self, source_id: int) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM sources WHERE id = ?", (source_id,)
            ).fetchone()
        return self._source(row)

    def create_source(self, source: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO sources (
                    label, base_url, scrapper_function, enabled,
                    schedule_time, schedule_days, max_retries,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source["label"],
                    source["base_url"],
                    source["scrapper_function"],
                    int(source["enabled"]),
                    source["schedule_time"],
                    json.dumps(source["schedule_days"]),
                    source["max_retries"],
                    now,
                    now,
                ),
            )
            source_id = cursor.lastrowid
        created = self.get_source(source_id)
        if created is None:
            raise RuntimeError("Created source could not be loaded")
        return created

    def update_source(
        self, source_id: int, source: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            cursor = connection.execute(
                """
                UPDATE sources
                SET label = ?, base_url = ?, scrapper_function = ?,
                    enabled = ?, schedule_time = ?, schedule_days = ?,
                    max_retries = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    source["label"],
                    source["base_url"],
                    source["scrapper_function"],
                    int(source["enabled"]),
                    source["schedule_time"],
                    json.dumps(source["schedule_days"]),
                    source["max_retries"],
                    utc_now(),
                    source_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
        return self.get_source(source_id)

    def delete_source(self, source_id: int) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM sources WHERE id = ?", (source_id,)
            )
        return cursor.rowcount > 0

    def create_run(
        self, source_id: int, processing_date: str, trigger_type: str
    ) -> str:
        run_id = str(uuid4())
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO scrape_runs (
                    id, source_id, processing_date, trigger_type, status,
                    started_at
                ) VALUES (?, ?, ?, ?, 'QUEUED', ?)
                """,
                (
                    run_id,
                    source_id,
                    processing_date,
                    trigger_type,
                    utc_now(),
                ),
            )
        return run_id

    def update_run_attempt(self, run_id: str, attempt: int) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE scrape_runs
                SET status = 'RUNNING', attempt = ?, error_message = NULL
                WHERE id = ?
                """,
                (attempt, run_id),
            )

    def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        pdf_path: str | None = None,
        sha256: str | None = None,
        duplicate_of: str | None = None,
        error_message: str | None = None,
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE scrape_runs
                SET status = ?, finished_at = ?, pdf_path = ?, sha256 = ?,
                    duplicate_of = ?, error_message = ?
                WHERE id = ?
                """,
                (
                    status,
                    utc_now(),
                    pdf_path,
                    sha256,
                    duplicate_of,
                    error_message,
                    run_id,
                ),
            )

    def find_duplicate(self, sha256: str, exclude_run_id: str) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT id FROM scrape_runs
                WHERE sha256 = ? AND id != ? AND status IN ('SUCCESS', 'DUPLICATE')
                ORDER BY finished_at
                LIMIT 1
                """,
                (sha256, exclude_run_id),
            ).fetchone()
        return row["id"] if row else None

    def list_runs(
        self, *, limit: int = 100, processing_date: str | None = None
    ) -> list[dict[str, Any]]:
        query = """
            SELECT scrape_runs.*, sources.label AS source_label
            FROM scrape_runs
            JOIN sources ON sources.id = scrape_runs.source_id
        """
        parameters: list[Any] = []
        if processing_date:
            query += " WHERE processing_date = ?"
            parameters.append(processing_date)
        query += " ORDER BY started_at DESC LIMIT ?"
        parameters.append(limit)
        with self.connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [dict(row) for row in rows]

    def has_run(self, source_id: int, processing_date: str) -> bool:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM scrape_runs
                WHERE source_id = ? AND processing_date = ?
                    AND trigger_type = 'scheduled'
                LIMIT 1
                """,
                (source_id, processing_date),
            ).fetchone()
        return row is not None

    def has_successful_run(self, source_id: int, processing_date: str) -> bool:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM scrape_runs
                WHERE source_id = ? AND processing_date = ?
                    AND status IN ('SUCCESS', 'DUPLICATE')
                LIMIT 1
                """,
                (source_id, processing_date),
            ).fetchone()
        return row is not None

    def record_health(
        self,
        source_id: int,
        *,
        is_healthy: bool,
        status_code: int | None,
        latency_ms: int,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        checked_at = utc_now()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO source_health (
                    source_id, checked_at, is_healthy, status_code,
                    latency_ms, error_message
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    checked_at,
                    int(is_healthy),
                    status_code,
                    latency_ms,
                    error_message,
                ),
            )
            health_id = cursor.lastrowid
            row = connection.execute(
                "SELECT * FROM source_health WHERE id = ?", (health_id,)
            ).fetchone()
        result = dict(row)
        result["is_healthy"] = bool(result["is_healthy"])
        return result

    def list_health(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT source_health.*, sources.label AS source_label,
                    sources.base_url
                FROM source_health
                JOIN sources ON sources.id = source_health.source_id
                ORDER BY checked_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        results = [dict(row) for row in rows]
        for result in results:
            result["is_healthy"] = bool(result["is_healthy"])
        return results

    def record_model_usage(
        self,
        *,
        task: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        estimated_cost: float,
        status: str,
        error_message: str | None = None,
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO model_usage (
                    id, task, model, prompt_tokens, completion_tokens,
                    estimated_cost, status, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    task,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    estimated_cost,
                    status,
                    error_message,
                    utc_now(),
                ),
            )

    def list_model_usage(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM model_usage ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
