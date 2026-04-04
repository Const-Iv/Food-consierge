"""
Deactivate venues with coordinates far from Kirov (>15km).
Also deactivate venues with no coordinates.
Run: python -m scripts.cleanup_far_venues [--dry-run]
"""
import math
import sqlite3
import sys
import config

KIROV_LAT, KIROV_LON = 58.6035, 49.6668
MAX_RADIUS_KM = 15


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def main():
    dry_run = "--dry-run" in sys.argv
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT id, name, address, lat, lon FROM venues WHERE is_active=1")
    rows = cur.fetchall()

    far_venues = []
    no_coords = []

    for r in rows:
        if r["lat"] is None or r["lon"] is None:
            no_coords.append(dict(r))
            continue
        dist = haversine_km(KIROV_LAT, KIROV_LON, r["lat"], r["lon"])
        if dist > MAX_RADIUS_KM:
            venue = dict(r)
            venue["distance_km"] = round(dist)
            far_venues.append(venue)

    print(f"Total active venues: {len(rows)}")
    print(f"Without coordinates: {len(no_coords)}")
    print(f"Far from Kirov (>{MAX_RADIUS_KM}km): {len(far_venues)}")

    if no_coords:
        print("\n--- Without coordinates ---")
        for v in no_coords[:20]:
            print(f"  [{v['id']}] {v['name']} — {v['address']}")

    if far_venues:
        print("\n--- Far from Kirov ---")
        for v in sorted(far_venues, key=lambda x: -x["distance_km"]):
            print(f"  [{v['id']}] {v['name']} — {v['address']} ({v['distance_km']} km)")

    if dry_run:
        print(f"\nDRY RUN: would deactivate {len(far_venues) + len(no_coords)} venues")
    else:
        ids_to_deactivate = [v["id"] for v in far_venues + no_coords]
        if ids_to_deactivate:
            placeholders = ",".join(["?"] * len(ids_to_deactivate))
            cur.execute(f"UPDATE venues SET is_active=0 WHERE id IN ({placeholders})", ids_to_deactivate)
            conn.commit()
            print(f"\nDeactivated {cur.rowcount} venues")
        else:
            print("\nNothing to deactivate")

    conn.close()


if __name__ == "__main__":
    main()
