#!/usr/bin/env python3
"""
Find venues that are likely closed and log them as candidates for deactivation.

Does NOT change is_active — only inserts rows into venue_candidates with
type='possibly_closed' so a human can review and act.

Criteria (ALL must be true):
  1. No reviews newer than 6 months (180 days), or zero reviews total.
  2. No VK-sourced events in the last 90 days.
  3. No events at all created in the last 90 days.
  4. Venue is "established" (id < 200 as proxy for created before 6 months ago).

Usage:
    python3 scripts/auto_deactivate.py

Env:
    DB_PATH — path to food_concierge.db
              (default: /root/food-concierge/data/food_concierge.db)
"""

import json
import logging
import os
import sqlite3
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "/root/food-concierge/data/food_concierge.db")

# Proxy for "venue has been active for at least 6 months":
# early venues have low IDs since IDs are assigned sequentially on import.
ESTABLISHED_VENUE_ID_THRESHOLD = 200


def ensure_candidates_table(conn: sqlite3.Connection) -> None:
    """Create venue_candidates table if it does not yet exist."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS venue_candidates (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            venue_id         INTEGER,
            candidate_type   TEXT,
            source           TEXT,
            data_json        TEXT,
            status           TEXT DEFAULT 'pending',
            created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(venue_id, candidate_type)
        )
        """
    )
    conn.commit()


def get_active_venues(conn: sqlite3.Connection) -> list[dict]:
    """Return all active venues that are old enough to be considered established."""
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, name, venue_type, address FROM venues "
        "WHERE is_active = 1 AND id < ?",
        (ESTABLISHED_VENUE_ID_THRESHOLD,),
    ).fetchall()
    return [dict(r) for r in rows]


def check_recent_reviews(conn: sqlite3.Connection, venue_id: int) -> tuple[int, str | None]:
    """Return (total_reviews, latest_date_str) for this venue.

    latest_date_str is None if there are no reviews.
    """
    row = conn.execute(
        "SELECT COUNT(*), MAX(date) FROM venue_reviews WHERE venue_id = ?",
        (venue_id,),
    ).fetchone()
    total = row[0] or 0
    latest = row[1]  # None if no reviews
    return total, latest


def has_recent_vk_events(conn: sqlite3.Connection, venue_id: int) -> bool:
    """True if there is at least one VK-sourced event created in the last 90 days."""
    row = conn.execute(
        """
        SELECT COUNT(*) FROM venue_events
        WHERE venue_id = ?
          AND source LIKE 'vk_%'
          AND created_at >= date('now', '-90 days')
        """,
        (venue_id,),
    ).fetchone()
    return (row[0] or 0) > 0


def has_recent_events(conn: sqlite3.Connection, venue_id: int) -> bool:
    """True if any event for this venue was created in the last 90 days."""
    row = conn.execute(
        """
        SELECT COUNT(*) FROM venue_events
        WHERE venue_id = ?
          AND created_at >= date('now', '-90 days')
        """,
        (venue_id,),
    ).fetchone()
    return (row[0] or 0) > 0


def build_reason(total_reviews: int, latest_review: str | None) -> str:
    """Human-readable explanation of why the venue is a candidate."""
    parts = []
    if total_reviews == 0:
        parts.append("no reviews at all")
    elif latest_review:
        parts.append(f"last review: {latest_review} (>6 months ago)")
    parts.append("no VK events in 90 days")
    parts.append("no events in 90 days")
    return "; ".join(parts)


def log_candidate(
    conn: sqlite3.Connection,
    venue: dict,
    reason: str,
    total_reviews: int,
    latest_review: str | None,
) -> bool:
    """Insert a venue_candidates row.  Returns True if newly inserted."""
    data = {
        "reason": reason,
        "total_reviews": total_reviews,
        "latest_review": latest_review,
        "checked_at": datetime.utcnow().isoformat(),
    }
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO venue_candidates
                (venue_id, candidate_type, source, data_json, status)
            VALUES (?, 'possibly_closed', 'auto_deactivate', ?, 'pending')
            """,
            (venue["id"], json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()
        return conn.execute(
            "SELECT changes()"
        ).fetchone()[0] > 0
    except sqlite3.IntegrityError:
        return False  # already logged from a previous run


def main() -> None:
    log.info("=== Auto-deactivate Candidate Finder ===")
    log.info("DB: %s", DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    ensure_candidates_table(conn)

    venues = get_active_venues(conn)
    log.info("Active established venues (id < %d): %d", ESTABLISHED_VENUE_ID_THRESHOLD, len(venues))

    candidates_found = 0
    candidates_new = 0

    for venue in venues:
        vid = venue["id"]
        name = venue["name"]

        # --- Criterion 1: reviews ---
        total_reviews, latest_review = check_recent_reviews(conn, vid)
        has_old_or_no_reviews = (
            total_reviews == 0
            or (
                latest_review is not None
                and latest_review < _six_months_ago()
            )
        )
        if not has_old_or_no_reviews:
            continue

        # --- Criterion 2: recent VK events ---
        if has_recent_vk_events(conn, vid):
            continue

        # --- Criterion 3: any recent events ---
        if has_recent_events(conn, vid):
            continue

        # All criteria met — this is a candidate
        candidates_found += 1
        reason = build_reason(total_reviews, latest_review)

        is_new = log_candidate(conn, venue, reason, total_reviews, latest_review)
        if is_new:
            candidates_new += 1

        status = "NEW" if is_new else "already logged"
        print(
            f"  [{status}] [{vid}] {name}"
            + (f" ({venue['venue_type']})" if venue.get("venue_type") else "")
            + f" — {reason}"
        )

    conn.close()

    log.info("=" * 60)
    log.info("Candidates found:     %d", candidates_found)
    log.info("Newly logged:         %d", candidates_new)
    log.info(
        "Action required: review venue_candidates WHERE candidate_type='possibly_closed'"
        " AND status='pending', then set is_active=0 manually if confirmed closed."
    )


def _six_months_ago() -> str:
    """Return ISO date string for 180 days ago, for comparison with TEXT date columns."""
    conn = sqlite3.connect(":memory:")
    row = conn.execute("SELECT date('now', '-180 days')").fetchone()
    conn.close()
    return row[0]


if __name__ == "__main__":
    main()
