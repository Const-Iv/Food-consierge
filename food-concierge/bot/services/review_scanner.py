"""
Review Scanner — scans active venues for quality issues and populates review_queue.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone

import aiosqlite

from bot.db.database import get_db_path

# Severity definitions in order: P0 (critical) → P3 (low)
_CHECKS = [
    {
        "severity": "P0",
        "issue_type": "broken_cta",
        "description": "No CTA links: missing url_2gis, maps_url, and url_yandex",
    },
    {
        "severity": "P1",
        "issue_type": "missing_menu",
        "description": "No menu data: dishes_json is empty or null",
    },
    {
        "severity": "P2",
        "issue_type": "missing_phone",
        "description": "No phone number",
    },
    {
        "severity": "P3",
        "issue_type": "low_rating",
        "description": "Low 2GIS rating (< 3.5)",
    },
]

_SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _has_broken_cta(venue: dict) -> bool:
    return (
        not venue.get("url_2gis")
        and not venue.get("maps_url")
        and not venue.get("url_yandex")
        and not venue.get("yandex_maps_url")
    )


def _has_missing_menu(venue: dict) -> bool:
    raw = venue.get("dishes_json")
    if not raw:
        return True
    try:
        parsed = json.loads(raw)
        return len(parsed) == 0
    except (json.JSONDecodeError, TypeError):
        return True


def _has_missing_phone(venue: dict) -> bool:
    return not venue.get("phone")


def _has_low_rating(venue: dict) -> bool:
    rating = venue.get("rating_2gis")
    if rating is None:
        return False
    return float(rating) < 3.5


_ISSUE_CHECKERS = {
    "broken_cta": _has_broken_cta,
    "missing_menu": _has_missing_menu,
    "missing_phone": _has_missing_phone,
    "low_rating": _has_low_rating,
}


async def scan_quality_issues() -> dict:
    """
    Scan all active venues and create review_queue entries for quality issues.
    Skips if an open (non-resolved, non-suppressed) issue already exists for
    the same entity+issue_type combination.

    Returns a dict with counts per issue_type.
    """
    db_path = get_db_path()
    created_counts: dict[str, int] = {}

    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row

        # Fetch all active venues
        async with db.execute(
            "SELECT * FROM venues WHERE is_active = 1"
        ) as cursor:
            venues = [dict(row) for row in await cursor.fetchall()]

        # Fetch all open issues in one query to build a dedup set
        async with db.execute(
            "SELECT entity_id, issue_type FROM review_queue "
            "WHERE entity_type = 'venue' AND status NOT IN ('resolved', 'suppressed')"
        ) as cursor:
            open_issues: set[tuple] = {
                (row[0], row[1]) for row in await cursor.fetchall()
            }

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        for venue in venues:
            vid = venue["id"]
            for check in _CHECKS:
                issue_type = check["issue_type"]
                checker = _ISSUE_CHECKERS[issue_type]

                if not checker(venue):
                    continue  # no issue

                if (vid, issue_type) in open_issues:
                    continue  # dedup: already open

                await db.execute(
                    "INSERT INTO review_queue "
                    "(entity_type, entity_id, severity, issue_type, status, description, created_at, updated_at) "
                    "VALUES ('venue', ?, ?, ?, 'new', ?, ?, ?)",
                    (vid, check["severity"], issue_type, check["description"], now, now),
                )
                open_issues.add((vid, issue_type))
                created_counts[issue_type] = created_counts.get(issue_type, 0) + 1

        await db.commit()

    return created_counts


async def get_review_queue(
    status: str | None = None,
    severity: str | None = None,
) -> list[dict]:
    """
    Return review_queue rows joined with venue names,
    ordered by severity (P0 first) then created_at.
    """
    db_path = get_db_path()

    conditions = ["rq.entity_type = 'venue'"]
    params: list = []

    if status:
        conditions.append("rq.status = ?")
        params.append(status)
    if severity:
        conditions.append("rq.severity = ?")
        params.append(severity)

    where_clause = " AND ".join(conditions)

    query = f"""
        SELECT
            rq.*,
            v.name AS venue_name
        FROM review_queue rq
        LEFT JOIN venues v ON v.id = rq.entity_id
        WHERE {where_clause}
        ORDER BY
            CASE rq.severity
                WHEN 'P0' THEN 0
                WHEN 'P1' THEN 1
                WHEN 'P2' THEN 2
                WHEN 'P3' THEN 3
                ELSE 9
            END,
            rq.created_at
    """

    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(query, params) as cursor:
            return [dict(row) for row in await cursor.fetchall()]


async def update_review_status(review_id: int, status: str) -> None:
    """
    Update the status of a review_queue entry.
    If status is 'suppressed', also deactivates the venue (is_active=0).
    """
    db_path = get_db_path()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    async with aiosqlite.connect(db_path) as db:
        resolved_at_expr = ", resolved_at = ?" if status in ("resolved", "suppressed") else ""
        params: list = [status, now]
        if resolved_at_expr:
            params.append(now)
        params.append(review_id)

        await db.execute(
            f"UPDATE review_queue SET status = ?, updated_at = ?{resolved_at_expr} WHERE id = ?",
            params,
        )

        if status == "suppressed":
            # Deactivate venue linked to this review entry
            async with db.execute(
                "SELECT entity_id FROM review_queue WHERE id = ?", (review_id,)
            ) as cursor:
                row = await cursor.fetchone()
            if row:
                await db.execute(
                    "UPDATE venues SET is_active = 0 WHERE id = ?", (row[0],)
                )

        await db.commit()


async def _count_open_issues(severities: list[str]) -> dict[str, int]:
    """
    Count open (status='new') issues grouped by severity for the given severities list.
    Returns dict like {'P0': 2, 'P1': 5}.
    """
    db_path = get_db_path()
    if not severities:
        return {}

    placeholders = ",".join("?" * len(severities))
    query = (
        f"SELECT severity, COUNT(*) FROM review_queue "
        f"WHERE status = 'new' AND severity IN ({placeholders}) "
        f"GROUP BY severity"
    )

    async with aiosqlite.connect(db_path) as db:
        async with db.execute(query, severities) as cursor:
            rows = await cursor.fetchall()

    return {row[0]: row[1] for row in rows}
