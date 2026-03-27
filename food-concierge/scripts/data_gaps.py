#!/usr/bin/env python3
"""Analyze data gaps in the venues database."""
import sqlite3
import json

DB = "data/food_concierge.db"
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

cur.execute("SELECT COUNT(*) FROM venues WHERE dishes_json IS NULL OR dishes_json = '[]'")
print(f"Без меню: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE cuisine IS NULL")
print(f"Без кухни: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE lat IS NULL")
print(f"Без координат: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE phone IS NULL OR phone = ''")
print(f"Без телефона: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE avg_check IS NULL")
print(f"Без среднего чека: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE (maps_url IS NULL OR maps_url = '') AND (yandex_maps_url IS NULL OR yandex_maps_url = '')")
print(f"Без ссылок на карты: {cur.fetchone()[0]}")

# Duplicates
cur.execute("SELECT name, COUNT(*) c FROM venues GROUP BY name HAVING c > 1 ORDER BY c DESC")
dupes = cur.fetchall()
if dupes:
    print(f"\nДубли по имени ({len(dupes)}):")
    for d in dupes:
        cur.execute("SELECT id, address, venue_type FROM venues WHERE name = ?", (d["name"],))
        rows = cur.fetchall()
        print(f"  {d['name']} ({d['c']}x):")
        for r in rows:
            print(f"    id={r['id']} addr={r['address'] or '-'} type={r['venue_type']}")

# Without cuisine by type
print("\nБез кухни по типу:")
cur.execute("SELECT venue_type, COUNT(*) c FROM venues WHERE cuisine IS NULL GROUP BY venue_type ORDER BY c DESC")
for r in cur.fetchall():
    print(f"  {(r[0] or '?'):12s}: {r[1]}")

# Without coords
print("\nБез координат:")
cur.execute("SELECT id, name, address FROM venues WHERE lat IS NULL ORDER BY id")
for r in cur.fetchall():
    print(f"  {r['id']:3d} | {r['name']:30s} | {r['address'] or '-'}")

# Venues with delivery but no menu — candidates for Chibbis/2GIS enrichment
print("\nС доставкой, но без меню:")
cur.execute("""
    SELECT id, name, venue_type FROM venues
    WHERE tags_json LIKE '%"delivery": true%'
    AND (dishes_json IS NULL OR dishes_json = '[]')
    ORDER BY name
""")
for r in cur.fetchall():
    print(f"  {r['id']:3d} | {r['name']:30s} | {r['venue_type']}")

conn.close()
