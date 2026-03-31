#!/usr/bin/env python3
"""
Parse menu photos from VK groups using Claude Vision.

For venues that have a VK group URL but no structured menu data,
this script:
1. Finds menu photo albums via VK API (title matches меню/прайс/цены)
2. Falls back to wall posts with photo attachments if albums yield < 3 dishes
3. Sends photos to Claude Vision to extract dishes (name, price, weight, КБЖУ)
4. Saves to venues.dishes_json

Usage:
  python scripts/parse_vk_menus.py [--venue-id ID] [--dry-run]

Env vars:
  VK_ACCESS_TOKEN    — VK service token (optional, increases rate limits)
  CLAUDE_PROXY_BASE_URL
  CLAUDE_PROXY_API_KEY
  CLAUDE_MODEL
  DB_PATH
"""
import asyncio
import base64
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

import aiosqlite
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

VK_TOKEN = os.environ.get("VK_ACCESS_TOKEN", "")
VK_API_VERSION = "5.199"
VK_API_BASE = "https://api.vk.com/method"

CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

SKIP_IF_HAS_DISHES = True
MAX_ALBUM_PHOTOS = 20
MAX_WALL_PHOTOS = 20
MIN_DISHES_FROM_ALBUMS = 3

_VK_SCREEN_NAME_RE = re.compile(r'vk\.com/([a-zA-Z0-9_.]+?)$')
_MENU_ALBUM_RE = re.compile(r'меню|прайс|цены|блюда|food|price', re.IGNORECASE)
_MENU_WALL_RE = re.compile(r'меню|прайс|цены|блюда|новое меню|обновили меню', re.IGNORECASE)


def extract_screen_name(vk_url: str) -> str | None:
    """Extract screen_name from a VK group URL."""
    m = _VK_SCREEN_NAME_RE.search(vk_url.rstrip("/"))
    return m.group(1) if m else None


def is_menu_album(title: str) -> bool:
    """Return True if album title suggests it contains menu photos."""
    return bool(_MENU_ALBUM_RE.search(title))


def pick_photo_url(sizes: list[dict]) -> str | None:
    """Pick the best-quality photo URL from VK photo sizes list.
    Prefers type 'z' (2560px), then 'y' (807px), then largest by width.
    """
    by_type = {s["type"]: s["url"] for s in sizes if s.get("url") and "type" in s}
    if "z" in by_type:
        return by_type["z"]
    if "y" in by_type:
        return by_type["y"]
    best = max(sizes, key=lambda s: s.get("width", 0), default=None)
    return best["url"] if best and best.get("url") else None


def dedup_dishes(dishes: list[dict]) -> list[dict]:
    """Remove duplicate dishes by name (case-insensitive, keep first occurrence)."""
    seen: set[str] = set()
    result = []
    for d in dishes:
        key = d.get("name", "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(d)
    return result
