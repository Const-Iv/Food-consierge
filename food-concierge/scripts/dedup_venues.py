#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Deduplication and enrichment of venues in food_concierge.db.

Strategy:
- "Generic" chibbis-only entries (address='Kirov', no street) that have at least
  one matching 2GIS entry with a real address are duplicates.
  Action: deactivate the generic entry, copy chibbis_url into the surviving entries.
- True address duplicates (KUB id=1 vs id=93): keep the one with more data.
- Chain branches with different real addresses are NOT duplicates — keep all.
"""
import sqlite3
import json
import sys
import os

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "food_concierge.db")

def count_filled_fields(row):
    count = 0
    for key in row.keys():
        val = row[key]
        if val is not None and val != "" and val != "[]" and val != "{}":
            count += 1
    return count

def merge_tags(tags_keep, tags_drop):
    d_keep = json.loads(tags_keep or "{}")
    d_drop = json.loads(tags_drop or "{}")
    for k, v in d_drop.items():
        if k not in d_keep or not d_keep[k]:
            d_keep[k] = v
    return json.dumps(d_keep, ensure_ascii=False)

def merge_dishes(dishes_keep, dishes_drop):
    if dishes_keep and dishes_keep != "[]":
        return dishes_keep
    if dishes_drop and dishes_drop != "[]":
        return dishes_drop
    return dishes_keep

def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    print("=" * 60)
    print("DIAGNOSTICS")
    print("=" * 60)

    cur.execute("SELECT COUNT(*) c FROM venues WHERE is_active = 1")
    total_active = cur.fetchone()["c"]
    print(f"Active venues before: {total_active}")

    cur.execute("SELECT COUNT(*) c FROM venues WHERE dishes_json IS NULL OR dishes_json = '[]'")
    print(f"Without menu: {cur.fetchone()['c']}")

    cur.execute("SELECT COUNT(*) c FROM venues WHERE lat IS NULL")
    print(f"Without coords: {cur.fetchone()['c']}")

    # ----------------------------------------------------------------
    # Step 1: Find all groups of duplicates (case-insensitive name)
    # ----------------------------------------------------------------
    cur.execute("""
        SELECT lower(name) lname, COUNT(*) c
        FROM venues
        WHERE is_active = 1
        GROUP BY lower(name)
        HAVING c > 1
        ORDER BY c DESC
    """)
    dup_groups = cur.fetchall()

    print(f"\nDuplicate name groups (case-insensitive): {len(dup_groups)}")
    for g in dup_groups:
        cur.execute(
            "SELECT id, name, address FROM venues WHERE lower(name) = ? AND is_active = 1",
            (g["lname"],)
        )
        rows = cur.fetchall()
        addr_list = ", ".join(f"id={r['id']} ({r['address'] or 'no addr'})" for r in rows)
        sys.stdout.buffer.write(f"  {g['lname']}: {addr_list}\n".encode("utf-8"))

    print()
    print("=" * 60)
    print("MERGING DUPLICATES")
    print("=" * 60)

    deactivated_count = 0

    # ----------------------------------------------------------------
    # Classify each group:
    #   - "generic_chibbis": one entry has address='Киров' (no street) + chibbis_url,
    #     others have real addresses → deactivate generic, copy chibbis_url to survivors
    #   - "true_duplicate": all entries at essentially same address or one is clearly empty
    # ----------------------------------------------------------------

    for g in dup_groups:
        cur.execute(
            "SELECT * FROM venues WHERE lower(name) = ? AND is_active = 1 ORDER BY id",
            (g["lname"],)
        )
        rows = cur.fetchall()
        if len(rows) < 2:
            continue

        # Separate generic chibbis-only (address='Киров') from real-address entries
        generic = [r for r in rows if (r["address"] or "").strip() == "Киров"]
        real_addr = [r for r in rows if (r["address"] or "").strip() != "Киров"]

        if generic and real_addr:
            # Case 1: generic chibbis entry + real-address branches
            # Deactivate generic entry(ies), copy their chibbis_url into real entries
            for g_row in generic:
                g_tags = json.loads(g_row["tags_json"] or "{}")
                chibbis_url = g_tags.get("chibbis_url", "")

                sys.stdout.buffer.write(
                    f"\n  '{g_row['name']}': deactivating generic id={g_row['id']} (address=Киров)\n".encode("utf-8")
                )

                if chibbis_url:
                    for real_row in real_addr:
                        new_tags = merge_tags(real_row["tags_json"], g_row["tags_json"])
                        new_dishes = merge_dishes(real_row["dishes_json"], g_row["dishes_json"])
                        cur.execute(
                            "UPDATE venues SET tags_json = ?, dishes_json = ? WHERE id = ?",
                            (new_tags, new_dishes, real_row["id"])
                        )
                        sys.stdout.buffer.write(
                            f"    -> copied chibbis_url to id={real_row['id']} ({real_row['address']})\n".encode("utf-8")
                        )

                cur.execute("UPDATE venues SET is_active = 0 WHERE id = ?", (g_row["id"],))
                deactivated_count += 1

        else:
            # Case 2: All entries have real addresses — check if truly different branches
            # KUB special case: id=1 (ул. Горького, 5) and id=93 (улица Горького, 5/1)
            # These are same physical location — deactivate the one with fewer filled fields
            # General rule: if addresses look very similar or one entry is clearly thin, merge
            scored = sorted([(count_filled_fields(r), r) for r in rows], key=lambda x: x[0], reverse=True)
            keep_score, keep_row = scored[0]

            # Check if any entry is clearly underpowered (score < half of best)
            to_drop = []
            to_keep = [keep_row]
            for score, row in scored[1:]:
                # Deactivate if: score is less than 60% of best AND address is very similar
                addr_keep = (keep_row["address"] or "").lower().replace(" ", "")
                addr_drop = (row["address"] or "").lower().replace(" ", "")
                is_similar_addr = (
                    addr_keep in addr_drop or
                    addr_drop in addr_keep or
                    addr_keep[:20] == addr_drop[:20]
                )
                if score < keep_score * 0.6 and is_similar_addr:
                    to_drop.append((score, row))
                else:
                    to_keep.append(row)

            if to_drop:
                for drop_score, drop_row in to_drop:
                    sys.stdout.buffer.write(
                        f"\n  '{drop_row['name']}': deactivating thin duplicate id={drop_row['id']} "
                        f"(score {drop_score} vs {keep_score})\n".encode("utf-8")
                    )
                    # Merge any unique data from drop to keep
                    new_tags = merge_tags(keep_row["tags_json"], drop_row["tags_json"])
                    new_dishes = merge_dishes(keep_row["dishes_json"], drop_row["dishes_json"])
                    new_maps = keep_row["maps_url"] or drop_row["maps_url"]
                    new_yandex = keep_row["yandex_maps_url"] or drop_row["yandex_maps_url"]
                    cur.execute(
                        "UPDATE venues SET tags_json=?, dishes_json=?, maps_url=?, yandex_maps_url=? WHERE id=?",
                        (new_tags, new_dishes, new_maps, new_yandex, keep_row["id"])
                    )
                    cur.execute("UPDATE venues SET is_active = 0 WHERE id = ?", (drop_row["id"],))
                    deactivated_count += 1
                    sys.stdout.buffer.write(
                        f"    keeping id={keep_row['id']} ({keep_row['address']})\n".encode("utf-8")
                    )
            else:
                sys.stdout.buffer.write(
                    f"\n  '{rows[0]['name']}': all {len(rows)} entries are distinct branches, keeping all\n".encode("utf-8")
                )

    conn.commit()
    print()

    # ----------------------------------------------------------------
    # Step 2: Add new Chibbis venues
    # ----------------------------------------------------------------
    print("=" * 60)
    print("ADDING NEW CHIBBIS VENUES")
    print("=" * 60)

    new_venues = [
        {
            "name": "Шашлык будешь",
            "address": "Киров",
            "venue_type": "restaurant",
            "cuisine": "кавказская",
            "menu_source_url": "https://chibbis.ru/kirov/restaurant/shashlyk-budesh/menu",
            "tags_json": json.dumps({
                "delivery": True,
                "chibbis_url": "https://chibbis.ru/kirov/restaurant/shashlyk-budesh/menu"
            }, ensure_ascii=False),
            "is_active": 1,
        },
        {
            "name": "Вкусно Чо",
            "address": "Киров",
            "venue_type": "cafe",
            "cuisine": None,
            "menu_source_url": "https://chibbis.ru/kirov/restaurant/vkusno-cho/menu",
            "tags_json": json.dumps({
                "delivery": True,
                "chibbis_url": "https://chibbis.ru/kirov/restaurant/vkusno-cho/menu"
            }, ensure_ascii=False),
            "is_active": 1,
        },
    ]

    for v in new_venues:
        cur.execute("SELECT id FROM venues WHERE lower(name) = lower(?)", (v["name"],))
        existing = cur.fetchone()
        if existing:
            sys.stdout.buffer.write(
                f"  '{v['name']}' already exists (id={existing['id']}), skipping\n".encode("utf-8")
            )
            continue

        cur.execute("""
            INSERT INTO venues (name, address, venue_type, cuisine, menu_source_url, tags_json, is_active)
            VALUES (:name, :address, :venue_type, :cuisine, :menu_source_url, :tags_json, :is_active)
        """, v)
        new_id = cur.lastrowid
        sys.stdout.buffer.write(
            f"  Added: '{v['name']}' -> id={new_id}\n".encode("utf-8")
        )

    conn.commit()

    # ----------------------------------------------------------------
    # Step 3: Final stats
    # ----------------------------------------------------------------
    print()
    print("=" * 60)
    print("FINAL STATISTICS")
    print("=" * 60)

    cur.execute("SELECT COUNT(*) c FROM venues WHERE is_active = 1")
    final_active = cur.fetchone()["c"]

    cur.execute("SELECT COUNT(*) c FROM venues WHERE is_active = 0")
    final_inactive = cur.fetchone()["c"]

    cur.execute("SELECT COUNT(*) c FROM venues")
    final_total = cur.fetchone()["c"]

    print(f"Total records in DB:       {final_total}")
    print(f"Active venues:             {final_active}")
    print(f"Deactivated (duplicates):  {final_inactive}")
    print(f"Duplicates deactivated:    {deactivated_count}")
    print(f"Active venues change:      {total_active} -> {final_active}")

    # Show remaining duplicate groups (if any)
    cur.execute("""
        SELECT lower(name) lname, COUNT(*) c
        FROM venues WHERE is_active = 1
        GROUP BY lower(name) HAVING c > 1 ORDER BY c DESC
    """)
    remaining = cur.fetchall()
    if remaining:
        print(f"\nRemaining groups with same name ({len(remaining)}) - kept as branches:")
        for r in remaining:
            sys.stdout.buffer.write(f"  {r['lname']} ({r['c']}x)\n".encode("utf-8"))

    conn.close()
    print()
    print("Done.")

if __name__ == "__main__":
    main()
