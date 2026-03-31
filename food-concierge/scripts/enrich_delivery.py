#!/usr/bin/env python3
"""Enrich venues with delivery data from Chibbis aggregator."""
import re
import sqlite3
import json
import os

DB = os.environ.get("DB_PATH", "data/food_concierge.db")

# Chibbis restaurants in Kirov (name -> slug)
CHIBBIS = {
    "Европа Пицца": "europa-pizza",
    "Токио": "tokio",
    "Суши Wok": "sushi-wok",
    "Сулугуни": "suluguni",
    "Япономания": "yaponomaniya",
    "Ниндзя Шеф": "ninja-shef",
    "Вкусный Домик": "vkusnyy-domik",
    "ROLIK": "rolik",
    "Фарфор": "farfor",
    "Данар": "danar",
    "Макароллыч": "makarollych",
    "Сушилка": "sushilka",
    "Маршалл Гриль": "marshall-grill",
    "Лапшичная": "lapshichnaya",
    "BIGROLLS": "bigrolls",
    "Галерея Суши": "galereya-sushi",
    "Shau": "shau",
    "Мореско": "moresko",
    "Царская шаурма": "tsarskaya-shaurma",
    "Миван": "kavkazskiy-restoran-mivan",
    "Большая столовая": "bolshaya-stolovaya",
    "Шаурма и точка!": "shaurma-i-tochka",
    "ВкусноБлин!": "vkusnoblin",
    "Мей Ли": "mei-li",
}


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    updated = 0
    added = 0

    for chibbis_name, slug in CHIBBIS.items():
        cur.execute(
            "SELECT id, name, tags_json FROM venues WHERE name = ? OR name LIKE ?",
            (chibbis_name, f"%{chibbis_name}%"),
        )
        row = cur.fetchone()

        chibbis_url = f"https://chibbis.ru/kirov/restaurant/{slug}/menu"

        if row:
            try:
                tags = json.loads(row["tags_json"]) if row["tags_json"] else {}
            except json.JSONDecodeError:
                tags = {}
            tags["delivery"] = True
            tags["chibbis"] = True
            tags["chibbis_url"] = chibbis_url

            cur.execute(
                "UPDATE venues SET tags_json = ? WHERE id = ?",
                (json.dumps(tags, ensure_ascii=False), row["id"]),
            )
            updated += 1
            print(f"  Updated: {row['name']} (id={row['id']})")
        else:
            tags = {
                "delivery": True,
                "dine_in": True,
                "takeaway": True,
                "wifi": False,
                "chibbis": True,
                "chibbis_url": chibbis_url,
            }
            cur.execute(
                "INSERT OR IGNORE INTO venues (name, address, venue_type, tags_json, is_active) "
                "VALUES (?, ?, ?, ?, 1)",
                (chibbis_name, "Киров", "delivery", json.dumps(tags, ensure_ascii=False)),
            )
            if cur.rowcount:
                added += 1
                print(f"  Added: {chibbis_name}")

    conn.commit()

    # Stats
    cur.execute("SELECT COUNT(*) FROM venues")
    total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM venues WHERE tags_json LIKE '%\"delivery\": true%' OR tags_json LIKE '%\"delivery\":true%'")
    with_delivery = cur.fetchone()[0]
    cur.execute("SELECT venue_type, COUNT(*) c FROM venues GROUP BY venue_type ORDER BY c DESC")
    types = cur.fetchall()
    conn.close()

    print(f"\nUpdated with delivery tag: {updated}")
    print(f"New delivery venues added: {added}")
    print(f"Total venues: {total}")
    print(f"With delivery: {with_delivery}")
    print(f"\nBy type:")
    for t in types:
        print(f"  {(t[0] or 'unset'):12s}: {t[1]}")


def discover_chibbis_venues(conn: sqlite3.Connection) -> dict[str, str]:
    """
    Scrape chibbis.ru/kirov/ to find restaurant slugs dynamically.
    Compares found slugs against CHIBBIS dict and the DB.

    Returns a dict of newly discovered {slug: chibbis_url} entries
    that are not yet in CHIBBIS or the DB.

    Requires: httpx (pip install httpx)
    """
    try:
        import httpx
    except ImportError:
        print("  [discover] httpx not installed — skipping dynamic discovery")
        return {}

    known_slugs = set(CHIBBIS.values())

    # Fetch DB slugs already stored in tags_json
    cur = conn.cursor()
    cur.execute("SELECT tags_json FROM venues WHERE tags_json LIKE '%chibbis_url%'")
    for row in cur.fetchall():
        try:
            tags = json.loads(row[0]) if row[0] else {}
            url = tags.get("chibbis_url", "")
            if "/restaurant/" in url:
                slug = url.split("/restaurant/")[-1].split("/")[0]
                known_slugs.add(slug)
        except json.JSONDecodeError:
            pass

    print("  [discover] fetching chibbis.ru/kirov/ ...")
    try:
        resp = httpx.get(
            "https://chibbis.ru/kirov/",
            headers={"User-Agent": "Mozilla/5.0 (compatible; FoodConcierge/1.0)"},
            timeout=15,
            follow_redirects=True,
        )
        resp.raise_for_status()
    except Exception as exc:
        print(f"  [discover] HTTP error: {exc}")
        return {}

    found_slugs = set(re.findall(r'/kirov/restaurant/([a-z0-9\-]+)(?:/|")', resp.text))
    print(f"  [discover] found {len(found_slugs)} slugs on page")

    new_slugs = found_slugs - known_slugs
    if not new_slugs:
        print("  [discover] no new slugs found")
        return {}

    print(f"  [discover] {len(new_slugs)} new slug(s) not in DB/CHIBBIS list:")
    result: dict[str, str] = {}
    for slug in sorted(new_slugs):
        url = f"https://chibbis.ru/kirov/restaurant/{slug}/menu"
        print(f"    WARNING: unknown Chibbis slug '{slug}' — {url}")
        result[slug] = url

    return result


if __name__ == "__main__":
    main()
    print()
    # Run dynamic discovery as a bonus step after the main hardcoded enrichment
    import sqlite3 as _sqlite3
    _conn = _sqlite3.connect(DB)
    _conn.row_factory = _sqlite3.Row
    discover_chibbis_venues(_conn)
    _conn.close()
