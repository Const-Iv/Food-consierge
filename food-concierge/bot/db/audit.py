"""Audit logging for admin actions."""

from __future__ import annotations
import json
import aiosqlite
from bot.db.database import get_db_path


async def log_audit(
    action: str,
    entity_type: str,
    entity_id: int,
    old_value=None,
    new_value=None,
    reason: str | None = None,
    actor: str = "system",
):
    """Write one row to the audit_log table.

    Parameters
    ----------
    action : str
        What happened — "edit", "toggle", "merge", "suppress", "status_change", etc.
    entity_type : str
        Kind of entity — "venue", "dish", "review_queue", "feature_flag", etc.
    entity_id : int
        Primary key of the affected entity.
    old_value : dict | None
        Previous state (will be JSON-encoded).
    new_value : dict | None
        New state (will be JSON-encoded).
    reason : str | None
        Optional human-readable reason.
    actor : str
        Who performed the action (default "system").
    """
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO audit_log (action, entity_type, entity_id, old_value, new_value, reason, actor) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                action,
                entity_type,
                entity_id,
                json.dumps(old_value, ensure_ascii=False) if old_value else None,
                json.dumps(new_value, ensure_ascii=False) if new_value else None,
                reason,
                actor,
            ),
        )
        await db.commit()
