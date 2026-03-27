"""Feature flags service with in-memory cache."""

import aiosqlite
from bot.db.database import get_db_path

_cache: dict[str, str] = {}

# Default flags seeded on first access
DEFAULT_FLAGS = {
    "response_target_count": ("3", "Target number of venue cards per response"),
    "familiar_max_quota": ("2", "Max familiar venues in a single response"),
    "new_min_quota": ("1", "Min new/exploration venues per response"),
    "venue_score_threshold": ("0.25", "Minimum total score for a venue to be considered"),
    "diversity_penalty_level": ("0.3", "Penalty applied for same-cuisine venues"),
    "confidence_min_level": ("low", "Minimum confidence level to show a venue"),
    "allow_2_results_fallback": ("true", "Allow showing 2 results when 3 unavailable"),
    "venue_radius_primary_km": ("2.0", "Primary search radius in km"),
    "venue_radius_extended_km": ("5.0", "Extended search radius in km"),
}


async def _ensure_defaults():
    """Seed default flags if the table is empty."""
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT COUNT(*) FROM feature_flags") as cur:
            count = (await cur.fetchone())[0]
        if count == 0:
            for name, (value, desc) in DEFAULT_FLAGS.items():
                await db.execute(
                    "INSERT OR IGNORE INTO feature_flags (name, value, description) VALUES (?, ?, ?)",
                    (name, value, desc),
                )
            await db.commit()


async def get_flag(name: str, default: str = "") -> str:
    """Get a flag value, using cache if available."""
    if name in _cache:
        return _cache[name]
    async with aiosqlite.connect(get_db_path()) as db:
        async with db.execute("SELECT value FROM feature_flags WHERE name = ?", (name,)) as cur:
            row = await cur.fetchone()
            val = row[0] if row else default
            _cache[name] = val
            return val


async def get_flag_float(name: str, default: float = 0.0) -> float:
    """Convenience: get a flag as float."""
    val = await get_flag(name, str(default))
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


async def get_flag_int(name: str, default: int = 0) -> int:
    """Convenience: get a flag as int."""
    val = await get_flag(name, str(default))
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


async def get_flag_bool(name: str, default: bool = False) -> bool:
    """Convenience: get a flag as bool."""
    val = await get_flag(name, str(default).lower())
    return val.lower() in ("true", "1", "yes")


async def set_flag(name: str, value: str):
    """Update a flag value in both cache and DB."""
    _cache[name] = value
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO feature_flags (name, value) VALUES (?, ?) "
            "ON CONFLICT(name) DO UPDATE SET value = ?, updated_at = CURRENT_TIMESTAMP",
            (name, value, value),
        )
        await db.commit()


async def get_all_flags() -> list[dict]:
    """Return all flags as list of dicts."""
    await _ensure_defaults()
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM feature_flags ORDER BY name") as cur:
            return [dict(r) for r in await cur.fetchall()]


def invalidate_cache():
    """Clear the in-memory cache."""
    _cache.clear()
