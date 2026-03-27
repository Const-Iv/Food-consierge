#!/usr/bin/env python3
import sqlite3, json

DB = "data/food_concierge.db"
conn = sqlite3.connect(DB)
cur = conn.cursor()

print("=== ИТОГО ===")
cur.execute("SELECT COUNT(*) FROM venues WHERE is_active=1")
print(f"Заведений: {cur.fetchone()[0]}")

cur.execute("SELECT venue_type, COUNT(*) c FROM venues GROUP BY venue_type ORDER BY c DESC")
print("\nПо типу:")
for r in cur.fetchall():
    print(f"  {(r[0] or '?'):12s}: {r[1]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE dishes_json IS NOT NULL AND dishes_json != '[]'")
print(f"\nС меню: {cur.fetchone()[0]}")

cur.execute("SELECT dishes_json FROM venues WHERE dishes_json IS NOT NULL AND dishes_json != '[]'")
total_dishes = sum(len(json.loads(r[0])) for r in cur.fetchall())
print(f"Всего блюд: {total_dishes}")

cur.execute("SELECT COUNT(*) FROM venues WHERE lat IS NOT NULL")
print(f"С координатами: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE tags_json LIKE '%\"delivery\": true%'")
print(f"С доставкой: {cur.fetchone()[0]}")

cur.execute("SELECT COUNT(*) FROM venues WHERE tags_json LIKE '%chibbis%'")
print(f"На Chibbis: {cur.fetchone()[0]}")

print("\nТоп по меню:")
cur.execute("SELECT name, dishes_json FROM venues WHERE dishes_json IS NOT NULL AND dishes_json != '[]' ORDER BY length(dishes_json) DESC LIMIT 10")
for r in cur.fetchall():
    cnt = len(json.loads(r[1]))
    print(f"  {r[0]:25s}: {cnt} блюд")

conn.close()
