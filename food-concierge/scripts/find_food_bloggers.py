#!/usr/bin/env python3
"""
Find food bloggers/reviewers in Kirov via VK API.
Uses newsfeed.search to discover groups posting about food in Kirov,
then enriches with groups.getById. Saves results to JSON.

Note: groups.search requires user token scope, so we use newsfeed.search
which works with service tokens.
"""
import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("find_food_bloggers")

VK_TOKEN = os.environ.get(
    "VK_ACCESS_TOKEN",
    "affa0b1baffa0b1baffa0b1bebacc4b90daaffaaffa0b1bc67bfe5e4fa1db43ae51d20d",
)
VK_API_VERSION = "5.199"
VK_API_BASE = "https://api.vk.com/method"

OUTPUT_PATH = os.environ.get(
    "OUTPUT_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "food_bloggers.json"),
)

SEARCH_QUERIES = [
    "еда Киров обзор",
    "рестораны Киров рекомендация",
    "где поесть Киров",
    "обзор ресторанов Киров",
    "фуд блогер Киров",
    "кафе Киров отзыв",
    "кулинария Киров",
    "доставка еды Киров",
    "гастрономия Киров",
    "новое меню Киров",
    "Киров кухня ресторан",
    "вкусно Киров еда",
]

# Food-related keywords for filtering
FOOD_KEYWORDS = [
    "еда", "ресторан", "кафе", "кулинар", "food", "фуд", "гастро",
    "поесть", "кухня", "рецепт", "доставка", "бургер", "пицца",
    "суши", "бар", "паб", "блюд", "обзор", "вкусно", "меню",
    "завтрак", "обед", "ужин", "десерт", "выпечк",
]

MIN_SUBSCRIBERS = 100


async def vk_api(client: httpx.AsyncClient, method: str, **params) -> dict:
    """Call VK API method."""
    params.update({"access_token": VK_TOKEN, "v": VK_API_VERSION})
    resp = await client.get(f"{VK_API_BASE}/{method}", params=params)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        logger.debug(f"VK API error in {method}: {data['error'].get('error_msg', '')}")
    return data


def is_food_related(name: str, description: str = "") -> bool:
    """Check if group/page is food-related."""
    text = (name + " " + description).lower()
    return any(kw in text for kw in FOOD_KEYWORDS)


async def discover_groups_via_newsfeed(client: httpx.AsyncClient) -> dict:
    """Use newsfeed.search to find groups posting about food in Kirov."""
    found_group_ids: set[int] = set()

    for query in SEARCH_QUERIES:
        logger.info(f"Searching newsfeed: {query}")
        try:
            data = await vk_api(
                client,
                "newsfeed.search",
                q=query,
                count=200,
                # Kirov area: lat=58.6, lon=49.67
                latitude=58.6035,
                longitude=49.6680,
            )

            items = data.get("response", {}).get("items", [])
            logger.info(f"  Found {len(items)} posts for '{query}'")

            for post in items:
                owner_id = post.get("owner_id", 0)
                # Negative owner_id = group/page
                if owner_id < 0:
                    found_group_ids.add(abs(owner_id))

        except Exception as e:
            logger.warning(f"Error searching '{query}': {e}")

        await asyncio.sleep(0.5)  # rate limit

    logger.info(f"Discovered {len(found_group_ids)} unique groups from newsfeed")
    return found_group_ids


async def enrich_groups(client: httpx.AsyncClient, group_ids: set[int]) -> list[dict]:
    """Get detailed info for discovered groups, filter by food-relevance and activity."""
    results = []
    ids_list = list(group_ids)

    # Get group info in batches of 200
    for i in range(0, len(ids_list), 200):
        batch = ids_list[i : i + 200]
        ids_str = ",".join(str(g) for g in batch)

        try:
            data = await vk_api(
                client,
                "groups.getById",
                group_ids=ids_str,
                fields="members_count,description,activity,status,city",
            )

            resp = data.get("response", {})
            groups = resp.get("groups", resp) if isinstance(resp, dict) else resp
            if not isinstance(groups, list):
                groups = []

            for g in groups:
                gid = g.get("id")
                name = g.get("name", "")
                desc = g.get("description", "") or ""
                activity = g.get("activity", "") or ""
                members = g.get("members_count", 0)
                screen_name = g.get("screen_name", f"club{gid}")

                # Check if Kirov-related
                city = g.get("city", {})
                city_title = city.get("title", "") if isinstance(city, dict) else ""
                all_text = f"{name} {desc} {activity} {city_title}".lower()
                is_kirov = "киров" in all_text or city.get("id") == 47

                if not is_kirov:
                    continue

                if not is_food_related(name, f"{desc} {activity}"):
                    continue

                if members < MIN_SUBSCRIBERS:
                    continue

                results.append({
                    "id": gid,
                    "name": name,
                    "screen_name": screen_name,
                    "description": desc[:300],
                    "activity": activity,
                    "members_count": members,
                    "city": city_title,
                })

        except Exception as e:
            logger.warning(f"Error enriching batch {i}: {e}")

        await asyncio.sleep(0.35)

    # Get last post date for each qualifying group
    for info in results:
        gid = info["id"]
        try:
            wall = await vk_api(client, "wall.get", owner_id=-gid, count=1)
            items = wall.get("response", {}).get("items", [])
            if items:
                info["last_post_date"] = items[0].get("date", 0)
                info["last_post_text"] = items[0].get("text", "")[:200]
            else:
                info["last_post_date"] = 0
                info["last_post_text"] = ""
        except Exception:
            info["last_post_date"] = 0
            info["last_post_text"] = ""

        await asyncio.sleep(0.35)

    # Filter inactive (no posts in last 30 days)
    cutoff = int((datetime.now(timezone.utc) - timedelta(days=30)).timestamp())
    active_results = []
    for info in results:
        if info.get("last_post_date", 0) >= cutoff:
            last_dt = datetime.fromtimestamp(
                info["last_post_date"], tz=timezone.utc
            ).strftime("%Y-%m-%d")
            active_results.append({
                "id": info["id"],
                "name": info["name"],
                "url": f"https://vk.com/{info['screen_name']}",
                "subscribers": info["members_count"],
                "description": info["description"],
                "activity": info["activity"],
                "last_post_date": last_dt,
                "last_post_preview": info.get("last_post_text", "")[:150],
            })

    # Sort by subscribers descending
    active_results.sort(key=lambda x: x["subscribers"], reverse=True)

    # Deduplicate by id
    seen = set()
    deduped = []
    for r in active_results:
        if r["id"] not in seen:
            seen.add(r["id"])
            deduped.append(r)

    return deduped


async def main():
    """Find food bloggers in Kirov and save to JSON."""
    async with httpx.AsyncClient(timeout=15) as client:
        logger.info("Discovering food-related VK groups in Kirov via newsfeed search...")
        group_ids = await discover_groups_via_newsfeed(client)

        if not group_ids:
            logger.warning("No groups discovered. VK API may be limiting results.")
            # Empty output
            os.makedirs(os.path.dirname(os.path.abspath(OUTPUT_PATH)), exist_ok=True)
            with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
                json.dump([], f)
            return

        logger.info(f"Enriching {len(group_ids)} groups...")
        results = await enrich_groups(client, group_ids)
        logger.info(f"After filtering: {len(results)} active food-related groups in Kirov")

    # Save
    os.makedirs(os.path.dirname(os.path.abspath(OUTPUT_PATH)), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    logger.info(f"Saved {len(results)} bloggers/groups to {OUTPUT_PATH}")

    # Print summary
    print(f"\n{'='*60}")
    print(f"Найдено {len(results)} активных фуд-страниц в Кирове:")
    print(f"{'='*60}")
    for r in results[:25]:
        print(f"  {r['name']}")
        print(f"    URL: {r['url']}")
        print(f"    Подписчики: {r['subscribers']}")
        print(f"    Последний пост: {r['last_post_date']}")
        print()


if __name__ == "__main__":
    asyncio.run(main())
