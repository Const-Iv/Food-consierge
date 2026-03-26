import json
import hashlib
import logging
from bot.db.queries import get_active_experiments, get_user_variant, assign_user_variant

logger = logging.getLogger(__name__)


def _deterministic_variant(user_id: int, experiment_name: str, variants: list[str]) -> str:
    key = f"{user_id}:{experiment_name}"
    h = int(hashlib.md5(key.encode()).hexdigest(), 16)
    return variants[h % len(variants)]


async def get_experiment_variants(user_id: int) -> dict[str, str]:
    experiments = await get_active_experiments()
    result = {}
    for exp in experiments:
        variants = json.loads(exp["variants"])
        if not variants:
            continue
        h = int(hashlib.md5(f"{user_id}:{exp['name']}:traffic".encode()).hexdigest(), 16)
        if (h % 100) >= exp["traffic_pct"]:
            continue
        existing = await get_user_variant(user_id, exp["id"])
        if existing:
            result[exp["name"]] = existing
        else:
            variant = _deterministic_variant(user_id, exp["name"], variants)
            await assign_user_variant(user_id, exp["id"], variant)
            result[exp["name"]] = variant
            logger.info(f"Assigned user {user_id} to {exp['name']}:{variant}")
    return result
