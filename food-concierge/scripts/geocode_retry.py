#!/usr/bin/env python3
"""Retry geocoding with cleaned addresses (strip ТЦ/ЖК/БЦ prefixes)."""
import asyncio
import re
import sqlite3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot.services.geocoder import geocode_address

DB = os.environ.get("DB_PATH", "data/food_concierge.db")


def clean_addr(addr):
    """Strip building/mall names for better Nominatim results."""
    # Remove "ТЦ Name, " "ЖК Name, " prefixes
    addr = re.sub(r"^(ТЦ|ЖК|БЦ|РЦ|ТРК)\s+[^,]+,\s*", "", addr)
    # Remove known prefixes like "Кировский универмаг, "
    addr = re.sub(r"^[А-Я][а-яА-Я\s]+(универмаг|рынок|рынка|отель),\s*", "", addr, flags=re.IGNORECASE)
    # Remove single-word prefixes like "Интурист, " "Юбилейный, " "Лето, "
    addr = re.sub(r"^[А-Яа-я]+,\s+(?=\S)", "", addr)
    # Remove "Фермерский рынок, " "Центральный рынок, " etc
    addr = re.sub(r"^[А-Яа-я]+\s+[а-я]+,\s*", "", addr)
    # Remove newlines
    addr = addr.split("\n")[0].strip()
    # Ensure city name present
    if "Киров" not in addr:
        addr = addr + ", Киров"
    return addr


async def main():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    cur.execute("SELECT id, name, address FROM venues WHERE lat IS NULL AND address IS NOT NULL")
    rows = cur.fetchall()

    geocoded = 0
    for vid, name, addr in rows:
        if not addr or "р-н" in addr or "Корзина" in addr:
            continue

        # Placeholder addresses: skip normal cleaning, try geocoding by venue name instead
        if addr in ("Киров", "Киров (доставка)"):
            name_query = f"{name}, Киров"
            geo = await geocode_address(name_query)
            if geo:
                cur.execute("UPDATE venues SET lat=?, lon=? WHERE id=?", (geo[0], geo[1], vid))
                geocoded += 1
                print(f"  OK (by name): {name} | '{name_query}' -> {geo[0]:.4f},{geo[1]:.4f}")
            else:
                print(f"  FAIL (by name): {name} | '{name_query}'")
            await asyncio.sleep(1.1)
            continue

        clean = clean_addr(addr)
        geo = await geocode_address(clean)
        if geo:
            cur.execute("UPDATE venues SET lat=?, lon=? WHERE id=?", (geo[0], geo[1], vid))
            geocoded += 1
            print(f"  OK: {name} | {clean} -> {geo[0]:.4f},{geo[1]:.4f}")
        else:
            print(f"  FAIL: {name} | {clean}")

        await asyncio.sleep(1.1)

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM venues WHERE lat IS NULL")
    still = cur.fetchone()[0]
    conn.close()

    print(f"\nGeocoded: {geocoded}")
    print(f"Still no coords: {still}")


if __name__ == "__main__":
    asyncio.run(main())
