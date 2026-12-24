import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from threading import Lock
from typing import Any

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


SCHEMA = "bolpatra_app"
REVIEWER_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")


class ReviewConflict(Exception):
    pass


class ReviewNotFound(Exception):
    pass


def database_dsn() -> str | None:
    if dsn := os.getenv("DATABASE_URL"):
        return dsn

    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    database = os.getenv("POSTGRES_DB")
    if not all((user, password, database)):
        return None

    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "postgres"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=user,
        password=password,
        dbname=database,
        sslmode=os.getenv("PGSSLMODE", "prefer"),
    )


class ReviewStore:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn if dsn is not None else database_dsn()
        self._schema_ready = False
        self._schema_lock = Lock()

    @property
    def is_configured(self) -> bool:
        return bool(self.dsn)

    def connect(self):
        if not self.dsn:
            raise RuntimeError(
                "Set DATABASE_URL or POSTGRES_USER, POSTGRES_PASSWORD, "
                "and POSTGRES_DB to enable review workflows"
            )
        if not self._schema_ready:
            with self._schema_lock:
                if not self._schema_ready:
                    self.initialize()
        return self._raw_connect()

    def _raw_connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def initialize(self) -> None:
        with self._raw_connect() as connection:
            connection.execute(
                f"""
                CREATE SCHEMA IF NOT EXISTS {SCHEMA};

                CREATE TABLE IF NOT EXISTS {SCHEMA}.reviewers (
                    reviewer_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL UNIQUE,
                    active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notice_reviews (
                    notice_id UUID PRIMARY KEY
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    assigned_to TEXT REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    locked_by TEXT REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    lock_expires_at TIMESTAMPTZ,
                    first_approved_by TEXT
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    second_approved_by TEXT
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    draft_payload JSONB,
                    version_no INTEGER NOT NULL DEFAULT 0,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notice_versions (
                    id BIGSERIAL PRIMARY KEY,
                    notice_id UUID NOT NULL
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    version_no INTEGER NOT NULL,
                    reviewer_id TEXT NOT NULL
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    snapshot JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (notice_id, version_no)
                );
                CREATE INDEX IF NOT EXISTS notice_versions_notice_idx
                    ON {SCHEMA}.notice_versions(notice_id, version_no DESC);

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notice_comments (
                    id BIGSERIAL PRIMARY KEY,
                    notice_id UUID NOT NULL
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    reviewer_id TEXT NOT NULL
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    comment TEXT NOT NULL CHECK (length(trim(comment)) > 0),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notice_events (
                    id BIGSERIAL PRIMARY KEY,
                    notice_id UUID NOT NULL
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    reviewer_id TEXT REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    event_type TEXT NOT NULL,
                    payload JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS notice_events_notice_idx
                    ON {SCHEMA}.notice_events(notice_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notice_extensions (
                    notice_id UUID PRIMARY KEY
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    data JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.saved_searches (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    reviewer_id TEXT NOT NULL
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    name TEXT NOT NULL,
                    criteria JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (reviewer_id, name)
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.organizations (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    canonical_name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL UNIQUE,
                    district TEXT,
                    aliases TEXT[] NOT NULL DEFAULT '{{}}',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS organizations_name_idx
                    ON {SCHEMA}.organizations USING GIN
                    (to_tsvector('simple', canonical_name));

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notice_links (
                    source_notice_id UUID NOT NULL
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    target_notice_id UUID NOT NULL
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    link_type TEXT NOT NULL CHECK (
                        link_type IN ('AMENDMENT', 'RESULT', 'DUPLICATE')
                    ),
                    created_by TEXT NOT NULL
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (source_notice_id, target_notice_id, link_type),
                    CHECK (source_notice_id <> target_notice_id)
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.bidder_accounts (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    email TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    phone TEXT,
                    whatsapp TEXT,
                    viber TEXT,
                    active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.bidder_subscriptions (
                    bidder_id UUID NOT NULL
                        REFERENCES {SCHEMA}.bidder_accounts(id) ON DELETE CASCADE,
                    category_id INTEGER,
                    district TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    CHECK (category_id IS NOT NULL OR district IS NOT NULL)
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.saved_tenders (
                    bidder_id UUID NOT NULL
                        REFERENCES {SCHEMA}.bidder_accounts(id) ON DELETE CASCADE,
                    notice_id UUID NOT NULL
                        REFERENCES public.notices(id) ON DELETE CASCADE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (bidder_id, notice_id)
                );

                CREATE TABLE IF NOT EXISTS {SCHEMA}.notification_outbox (
                    id BIGSERIAL PRIMARY KEY,
                    bidder_id UUID REFERENCES {SCHEMA}.bidder_accounts(id)
                        ON DELETE SET NULL,
                    channel TEXT NOT NULL CHECK (
                        channel IN ('EMAIL', 'SMS', 'WHATSAPP', 'VIBER')
                    ),
                    destination TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
                        status IN ('PENDING', 'SENDING', 'SENT', 'FAILED')
                    ),
                    scheduled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    sent_at TIMESTAMPTZ,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS notification_outbox_pending_idx
                    ON {SCHEMA}.notification_outbox(status, scheduled_at);

                CREATE TABLE IF NOT EXISTS {SCHEMA}.report_schedules (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    reviewer_id TEXT NOT NULL
                        REFERENCES {SCHEMA}.reviewers(reviewer_id),
                    name TEXT NOT NULL,
                    criteria JSONB NOT NULL,
                    cron_expression TEXT NOT NULL,
                    email TEXT NOT NULL,
                    active BOOLEAN NOT NULL DEFAULT TRUE,
                    last_run_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
        self._schema_ready = True

    def list_reviewers(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            return connection.execute(
                f"""
                SELECT reviewer_id, display_name, active
                FROM {SCHEMA}.reviewers
                WHERE active = TRUE
                ORDER BY display_name
                """
            ).fetchall()

    def get_review_state(self, notice_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            return connection.execute(
                f"""
                SELECT nr.notice_id, nr.assigned_to, assigned.display_name
                           AS assigned_name, nr.locked_by,
                       locked.display_name AS lock_owner,
                       nr.lock_expires_at, nr.first_approved_by,
                       first.display_name AS first_approver,
                       nr.second_approved_by, second.display_name
                           AS second_approver,
                       nr.draft_payload, nr.version_no, nr.updated_at
                FROM {SCHEMA}.notice_reviews nr
                LEFT JOIN {SCHEMA}.reviewers assigned
                    ON assigned.reviewer_id = nr.assigned_to
                LEFT JOIN {SCHEMA}.reviewers locked
                    ON locked.reviewer_id = nr.locked_by
                LEFT JOIN {SCHEMA}.reviewers first
                    ON first.reviewer_id = nr.first_approved_by
                LEFT JOIN {SCHEMA}.reviewers second
                    ON second.reviewer_id = nr.second_approved_by
                WHERE nr.notice_id = %s
                """,
                (notice_id,),
            ).fetchone()

    def create_reviewer(self, reviewer_id: str, display_name: str) -> dict[str, Any]:
        reviewer_id = reviewer_id.strip().lower()
        display_name = display_name.strip()
        if not REVIEWER_ID.fullmatch(reviewer_id):
            raise ValueError(
                "Reviewer ID must be 2-64 lowercase letters, numbers, "
                "hyphens, or underscores"
            )
        if not display_name:
            raise ValueError("Reviewer display name is required")

        with self.connect() as connection:
            row = connection.execute(
                f"""
                INSERT INTO {SCHEMA}.reviewers (reviewer_id, display_name)
                VALUES (%s, %s)
                ON CONFLICT (reviewer_id) DO UPDATE
                SET display_name = EXCLUDED.display_name, active = TRUE
                RETURNING reviewer_id, display_name, active
                """,
                (reviewer_id, display_name),
            ).fetchone()
        return row

    def claim_notice(
        self, notice_id: str, reviewer_id: str, lock_seconds: int = 300
    ) -> dict[str, Any]:
        with self.connect() as connection:
            reviewer = connection.execute(
                f"""
                SELECT reviewer_id FROM {SCHEMA}.reviewers
                WHERE reviewer_id = %s AND active
                """,
                (reviewer_id,),
            ).fetchone()
            if reviewer is None:
                raise ReviewNotFound("Reviewer not found")
            row = connection.execute(
                f"""
                INSERT INTO {SCHEMA}.notice_reviews
                    (notice_id, locked_by, lock_expires_at)
                VALUES (%s, %s, NOW() + (%s * INTERVAL '1 second'))
                ON CONFLICT (notice_id) DO UPDATE
                SET locked_by = EXCLUDED.locked_by,
                    lock_expires_at = EXCLUDED.lock_expires_at,
                    updated_at = NOW()
                WHERE {SCHEMA}.notice_reviews.lock_expires_at IS NULL
                   OR {SCHEMA}.notice_reviews.lock_expires_at < NOW()
                   OR {SCHEMA}.notice_reviews.locked_by = EXCLUDED.locked_by
                RETURNING notice_id, locked_by, lock_expires_at
                """,
                (notice_id, reviewer_id, lock_seconds),
            ).fetchone()
            if row is None:
                raise ReviewConflict("Notice is locked by another reviewer")
            self._event(connection, notice_id, reviewer_id, "LOCKED", {})
        return row

    def release_notice(self, notice_id: str, reviewer_id: str) -> None:
        with self.connect() as connection:
            row = connection.execute(
                f"""
                UPDATE {SCHEMA}.notice_reviews
                SET locked_by = NULL, lock_expires_at = NULL, updated_at = NOW()
                WHERE notice_id = %s AND locked_by = %s
                RETURNING notice_id
                """,
                (notice_id, reviewer_id),
            ).fetchone()
            if row is None:
                raise ReviewConflict("The notice is not locked by this reviewer")
            self._event(connection, notice_id, reviewer_id, "UNLOCKED", {})

    def assign_notice(
        self, notice_id: str, reviewer_id: str, actor_id: str
    ) -> dict[str, Any]:
        with self.connect() as connection:
            reviewer = connection.execute(
                f"SELECT reviewer_id FROM {SCHEMA}.reviewers WHERE reviewer_id = %s AND active",
                (reviewer_id,),
            ).fetchone()
            if reviewer is None:
                raise ReviewNotFound("Reviewer not found")
            row = connection.execute(
                f"""
                INSERT INTO {SCHEMA}.notice_reviews
                    (notice_id, assigned_to)
                VALUES (%s, %s)
                ON CONFLICT (notice_id) DO UPDATE
                SET assigned_to = EXCLUDED.assigned_to, updated_at = NOW()
                RETURNING notice_id, assigned_to, updated_at
                """,
                (notice_id, reviewer_id),
            ).fetchone()
            self._event(
                connection,
                notice_id,
                actor_id,
                "ASSIGNED",
                {"assigned_to": reviewer_id},
            )
        return row

    def save_draft(
        self, notice_id: str, reviewer_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        serialized = Jsonb(payload)
        with self.connect() as connection:
            review = connection.execute(
                f"""
                SELECT draft_payload, version_no, locked_by, lock_expires_at
                FROM {SCHEMA}.notice_reviews
                WHERE notice_id = %s
                FOR UPDATE
                """,
                (notice_id,),
            ).fetchone()
            if review is None:
                raise ReviewNotFound("Notice review state not found")
            if (
                review["locked_by"] != reviewer_id
                or review["lock_expires_at"] is None
                or review["lock_expires_at"] <= datetime.now(timezone.utc)
            ):
                raise ReviewConflict("Claim this notice before editing")

            version_no = review["version_no"] + 1
            if review["draft_payload"] is not None:
                connection.execute(
                    f"""
                    INSERT INTO {SCHEMA}.notice_versions
                        (notice_id, version_no, reviewer_id, snapshot)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (notice_id, version_no) DO UPDATE
                    SET reviewer_id = EXCLUDED.reviewer_id,
                        snapshot = EXCLUDED.snapshot,
                        created_at = NOW()
                    """,
                    (
                        notice_id,
                        review["version_no"],
                        reviewer_id,
                        review["draft_payload"],
                    ),
                )
                connection.execute(
                    f"""
                    DELETE FROM {SCHEMA}.notice_versions
                    WHERE notice_id = %s AND version_no > %s
                    """,
                    (notice_id, review["version_no"]),
                )
            row = connection.execute(
                f"""
                UPDATE {SCHEMA}.notice_reviews
                SET draft_payload = %s, version_no = %s, updated_at = NOW(),
                    lock_expires_at = NOW() + INTERVAL '5 minutes'
                WHERE notice_id = %s AND locked_by = %s
                RETURNING notice_id, version_no, updated_at
                """,
                (serialized, version_no, notice_id, reviewer_id),
            ).fetchone()
            self._event(
                connection,
                notice_id,
                reviewer_id,
                "DRAFT_SAVED",
                {"version_no": version_no},
            )
        return row

    def approve_notice(self, notice_id: str, reviewer_id: str) -> dict[str, Any]:
        with self.connect() as connection:
            review = self._locked_review(connection, notice_id, reviewer_id)
            if review["first_approved_by"] is None:
                connection.execute(
                    f"""
                    UPDATE {SCHEMA}.notice_reviews
                    SET first_approved_by = %s, locked_by = NULL,
                        lock_expires_at = NULL, updated_at = NOW()
                    WHERE notice_id = %s
                    """,
                    (reviewer_id, notice_id),
                )
                self._event(
                    connection,
                    notice_id,
                    reviewer_id,
                    "APPROVED_STAGE_1",
                    {"version_no": review["version_no"]},
                )
                return {
                    "notice_id": notice_id,
                    "status": "AWAITING_SECOND_APPROVAL",
                    "first_approved_by": reviewer_id,
                }

            if review["first_approved_by"] == reviewer_id:
                raise ReviewConflict(
                    "Second approval must come from a different reviewer"
                )

            self._apply_payload(
                connection,
                notice_id,
                review["draft_payload"],
                reviewer_id,
                "APPROVED",
            )
            connection.execute(
                f"""
                UPDATE {SCHEMA}.notice_reviews
                SET second_approved_by = %s, locked_by = NULL,
                    lock_expires_at = NULL, updated_at = NOW()
                WHERE notice_id = %s
                """,
                (reviewer_id, notice_id),
            )
            self._event(
                connection,
                notice_id,
                reviewer_id,
                "APPROVED_STAGE_2",
                {"first_approved_by": review["first_approved_by"]},
            )
        return {"notice_id": notice_id, "status": "APPROVED"}

    def reject_notice(self, notice_id: str, reviewer_id: str) -> dict[str, Any]:
        with self.connect() as connection:
            review = self._locked_review(connection, notice_id, reviewer_id)
            self._apply_payload(
                connection,
                notice_id,
                review["draft_payload"],
                reviewer_id,
                "REJECTED",
            )
            connection.execute(
                f"""
                UPDATE {SCHEMA}.notice_reviews
                SET locked_by = NULL, lock_expires_at = NULL, updated_at = NOW()
                WHERE notice_id = %s
                """,
                (notice_id,),
            )
            self._event(
                connection,
                notice_id,
                reviewer_id,
                "REJECTED",
                {"version_no": review["version_no"]},
            )
        return {"notice_id": notice_id, "status": "REJECTED"}

    def undo(self, notice_id: str, reviewer_id: str) -> dict[str, Any]:
        with self.connect() as connection:
            review = connection.execute(
                f"""
                SELECT draft_payload, version_no, locked_by, lock_expires_at
                FROM {SCHEMA}.notice_reviews
                WHERE notice_id = %s
                FOR UPDATE
                """,
                (notice_id,),
            ).fetchone()
            if review is None:
                raise ReviewNotFound("Notice review state not found")
            if (
                review["locked_by"] != reviewer_id
                or review["lock_expires_at"] is None
                or review["lock_expires_at"] <= datetime.now(timezone.utc)
            ):
                raise ReviewConflict("Claim this notice before undoing changes")
            previous = connection.execute(
                f"""
                SELECT version_no, snapshot
                FROM {SCHEMA}.notice_versions
                WHERE notice_id = %s AND version_no < %s
                ORDER BY version_no DESC LIMIT 1
                """,
                (notice_id, review["version_no"]),
            ).fetchone()
            if previous is None:
                raise ReviewConflict("No earlier version is available")

            version_no = previous["version_no"]
            row = connection.execute(
                f"""
                UPDATE {SCHEMA}.notice_reviews
                SET draft_payload = %s, version_no = %s, updated_at = NOW(),
                    lock_expires_at = NOW() + INTERVAL '5 minutes'
                WHERE notice_id = %s
                RETURNING notice_id, version_no, draft_payload, updated_at
                """,
                (previous["snapshot"], version_no, notice_id),
            ).fetchone()
            self._event(
                connection,
                notice_id,
                reviewer_id,
                "UNDO",
                {"version_no": version_no},
            )
        return row

    def add_comment(
        self, notice_id: str, reviewer_id: str, comment: str
    ) -> dict[str, Any]:
        comment = comment.strip()
        if not comment:
            raise ValueError("Comment cannot be empty")
        with self.connect() as connection:
            row = connection.execute(
                f"""
                INSERT INTO {SCHEMA}.notice_comments
                    (notice_id, reviewer_id, comment)
                VALUES (%s, %s, %s)
                RETURNING id, notice_id, reviewer_id, comment, created_at
                """,
                (notice_id, reviewer_id, comment),
            ).fetchone()
            self._event(
                connection,
                notice_id,
                reviewer_id,
                "COMMENTED",
                {"comment_id": row["id"]},
            )
        return row

    def list_comments(self, notice_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            return connection.execute(
                f"""
                SELECT c.id, c.notice_id, c.reviewer_id, r.display_name,
                       c.comment, c.created_at
                FROM {SCHEMA}.notice_comments c
                JOIN {SCHEMA}.reviewers r USING (reviewer_id)
                WHERE c.notice_id = %s
                ORDER BY c.created_at
                """,
                (notice_id,),
            ).fetchall()

    def list_versions(self, notice_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            return connection.execute(
                f"""
                SELECT v.version_no, v.reviewer_id, r.display_name,
                       v.snapshot, v.created_at
                FROM {SCHEMA}.notice_versions v
                JOIN {SCHEMA}.reviewers r USING (reviewer_id)
                WHERE v.notice_id = %s
                ORDER BY v.version_no DESC
                """,
                (notice_id,),
            ).fetchall()

    @staticmethod
    def _locked_review(connection, notice_id: str, reviewer_id: str):
        review = connection.execute(
            f"""
            SELECT draft_payload, version_no, locked_by, lock_expires_at,
                   first_approved_by
            FROM {SCHEMA}.notice_reviews
            WHERE notice_id = %s
            FOR UPDATE
            """,
            (notice_id,),
        ).fetchone()
        if review is None:
            raise ReviewNotFound("Notice review state not found")
        if (
            review["locked_by"] != reviewer_id
            or review["lock_expires_at"] is None
            or review["lock_expires_at"] <= datetime.now(timezone.utc)
        ):
            raise ReviewConflict("Claim this notice before reviewing it")
        return review

    @staticmethod
    def _apply_payload(
        connection, notice_id, payload, reviewer_id, verification_status
    ):
        payload = payload or {}
        values = {
            "public_entity_name": payload.get("public_entity_name"),
            "district": payload.get("district"),
            "publishing_date": payload.get("publishing_date"),
            "submission_date": payload.get("submission_date"),
            "work_locations": payload.get("work_locations") or [],
            "bidfee": payload.get("bidfee") or [],
            "public_entity_group": payload.get("public_entity_group"),
            "notice_category": payload.get("notice_category"),
            "ocr_text": payload.get("ocr_text"),
            "char_count": payload.get("char_count"),
            "verification_status": verification_status,
            "reviewed_by": reviewer_id,
        }
        row = connection.execute(
            """
            UPDATE public.notices
            SET public_entity_name = %(public_entity_name)s,
                district = %(district)s,
                publishing_date = %(publishing_date)s,
                submission_date = %(submission_date)s,
                work_locations = %(work_locations)s,
                bidfee = %(bidfee)s,
                public_entity_group = %(public_entity_group)s,
                notice_category = %(notice_category)s,
                ocr_text = %(ocr_text)s,
                char_count = %(char_count)s,
                verification_status = %(verification_status)s,
                reviewed_by = %(reviewed_by)s,
                reviewed_at = NOW(),
                updated_at = NOW()
            WHERE id = %(notice_id)s
            RETURNING id
            """,
            {**values, "notice_id": notice_id},
        ).fetchone()
        if row is None:
            raise ReviewNotFound("Notice not found")

        categories = payload.get("project_category") or []
        if isinstance(categories, str):
            try:
                categories = json.loads(categories)
            except json.JSONDecodeError as error:
                raise ValueError("Project categories are not valid JSON") from error
        category_ids = [
            int(item["id"] if isinstance(item, dict) else item)
            for item in categories
        ]
        connection.execute(
            "DELETE FROM public.notice_project_categories WHERE notice_id = %s",
            (notice_id,),
        )
        if category_ids:
            connection.executemany(
                """
                INSERT INTO public.notice_project_categories
                    (notice_id, project_category_id)
                VALUES (%s, %s)
                """,
                [(notice_id, category_id) for category_id in category_ids],
            )

        works = payload.get("works") or []
        connection.execute(
            "DELETE FROM public.notice_works WHERE notice_id = %s",
            (notice_id,),
        )
        for work in works:
            raw_price = work.get("price")
            try:
                price = Decimal(str(raw_price)) if raw_price not in (None, "") else None
            except InvalidOperation as error:
                raise ValueError("Work price must be numeric") from error
            connection.execute(
                """
                INSERT INTO public.notice_works
                    (notice_id, tender_number, work_awarded, price)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    notice_id,
                    work.get("tender_number"),
                    work.get("work_awarded") or "",
                    price,
                ),
            )

        extension_data = {
            key: payload[key]
            for key in (
                "bid_security",
                "summary",
                "translated_text",
                "eligibility_criteria",
                "field_confidence",
                "ocr_confidence",
            )
            if key in payload
        }
        connection.execute(
            f"""
            INSERT INTO {SCHEMA}.notice_extensions (notice_id, data)
            VALUES (%s, %s)
            ON CONFLICT (notice_id) DO UPDATE
            SET data = EXCLUDED.data, updated_at = NOW()
            """,
            (notice_id, Jsonb(extension_data)),
        )

    @staticmethod
    def _event(connection, notice_id, reviewer_id, event_type, payload):
        connection.execute(
            f"""
            INSERT INTO {SCHEMA}.notice_events
                (notice_id, reviewer_id, event_type, payload)
            VALUES (%s, %s, %s, %s)
            """,
            (notice_id, reviewer_id, event_type, Jsonb(payload)),
        )
