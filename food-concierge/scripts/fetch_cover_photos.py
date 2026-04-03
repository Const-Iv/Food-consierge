"""
Fetch venue cover photos from VK albums.

For each active venue with a VK URL:
1. Resolve group ID
2. Get wall photos (recent posts with photos)
3. Pick the largest horizontal photo
4. Store URL in venues.cover_photo_url

Run: python3 scripts/fetch_cover_photos.py [--force]
"""
import sqlite3
import json
import re
import sys
import time
import requests

DB_PATH = '/root/food-concierge/data/food_concierge.db'
VK_TOKEN = 'affa0b1baffa0b1baffa0b1bebacc4b90daaffaaffa0b1bc67bfe5e4fa1db43ae51d20d'
VK_V = '5.199'

HEADERS = {'User-Agent': 'Mozilla/5.0'}


def vk_get(method: str, params: dict) -> dict:
    params.update({'v': VK_V, 'access_token': VK_TOKEN})
    try:
        r = requests.get(f'https://api.vk.com/method/{method}', params=params,
                         headers=HEADERS, timeout=15)
        return r.json().get('response', {})
    except Exception as e:
        print(f'  VK error {method}: {e}')
        return {}


def extract_vk_group_id(vk_url: str) -> str | None:
    """Extract VK group short name or ID from URL."""
    if not vk_url:
        return None
    m = re.search(r'vk\.com/(club(\d+)|public(\d+)|([^/?#\s]+))', vk_url)
    if not m:
        return None
    if m.group(2):  # club123
        return m.group(2)
    if m.group(3):  # public123
        return m.group(3)
    return m.group(4)  # short name


def get_best_size(sizes: list) -> dict | None:
    """Get the largest photo size, prefer horizontal orientation."""
    if not sizes:
        return None
    # Filter out impg (requires auth redirect)
    valid = [s for s in sizes if '/impg/' not in s.get('url', '') and '/s/v1/' not in s.get('url', '')]
    if not valid:
        valid = sizes
    # Size type order: w > z > y > x > r > q > p > o > m > s
    type_order = {'w': 0, 'z': 1, 'y': 2, 'x': 3, 'r': 4, 'q': 5, 'p': 6, 'o': 7, 'm': 8, 's': 9}
    valid.sort(key=lambda s: (type_order.get(s.get('type', 'z'), 5),
                               -(s.get('width', 0) or 0)))
    best = valid[0]
    # Prefer horizontal (wider than tall) for cover photos
    w = best.get('width', 0) or 0
    h = best.get('height', 0) or 0
    if h > 0 and w / h < 0.8:
        # Portrait — try to find a more horizontal one
        for s in valid:
            sw = s.get('width', 0) or 0
            sh = s.get('height', 0) or 0
            if sh > 0 and sw / sh >= 0.8 and sw >= 400:
                return s
    return best


def get_cover_from_wall(group_id: str) -> str | None:
    """Get best photo URL from recent wall posts."""
    resp = vk_get('wall.get', {
        'owner_id': f'-{group_id}' if group_id.isdigit() else None,
        'domain': group_id if not group_id.isdigit() else None,
        'count': 20, 'filter': 'owner',
    })
    items = resp.get('items', []) if isinstance(resp, dict) else []

    best_url = None
    best_size = 0

    for post in items:
        for att in post.get('attachments', []):
            if att.get('type') != 'photo':
                continue
            photo = att['photo']
            sizes = photo.get('sizes', [])
            sz = get_best_size(sizes)
            if not sz:
                continue
            url = sz.get('url', '')
            w = sz.get('width', 0) or 0
            h = sz.get('height', 0) or 0
            area = w * h
            if area > best_size and url and '/impg/' not in url:
                best_size = area
                best_url = url

    return best_url


def get_cover_from_album(group_id: str) -> str | None:
    """Fallback: get photo from VK album (first non-system album)."""
    gid_num = group_id if group_id.isdigit() else None
    if not gid_num:
        # Resolve name to ID first
        resp = vk_get('groups.getById', {'group_id': group_id, 'fields': 'id'})
        groups = resp.get('groups', []) if isinstance(resp, dict) else []
        if groups:
            gid_num = str(groups[0]['id'])
    if not gid_num:
        return None

    albums = vk_get('photos.getAlbums', {'owner_id': f'-{gid_num}', 'need_system': 0})
    album_items = albums.get('items', []) if isinstance(albums, dict) else []
    if not album_items:
        return None

    # Use first album
    album_id = album_items[0]['id']
    photos = vk_get('photos.get', {
        'owner_id': f'-{gid_num}', 'album_id': album_id,
        'photo_sizes': 1, 'count': 5, 'rev': 1,
    })
    photo_items = photos.get('items', []) if isinstance(photos, dict) else []

    for photo in photo_items:
        sizes = photo.get('sizes', [])
        sz = get_best_size(sizes)
        if sz:
            url = sz.get('url', '')
            if url and '/impg/' not in url:
                return url
    return None


def main():
    force = '--force' in sys.argv
    conn = sqlite3.connect(DB_PATH)

    rows = conn.execute(
        """SELECT id, name, vk FROM venues
           WHERE is_active=1 AND vk IS NOT NULL AND vk != ''
           AND (cover_photo_url IS NULL OR cover_photo_url = '' OR ?)
           ORDER BY id""",
        (1 if force else 0,)
    ).fetchall()

    print(f'Venues with VK to process: {len(rows)}')
    updated = 0
    failed = 0

    for vid, name, vk_url in rows:
        group_id = extract_vk_group_id(vk_url)
        if not group_id:
            print(f'[{vid}] {name}: cannot parse VK URL: {vk_url}')
            failed += 1
            continue

        print(f'[{vid}] {name} ({group_id}) ... ', end='', flush=True)

        photo_url = get_cover_from_wall(group_id)
        if not photo_url:
            photo_url = get_cover_from_album(group_id)

        if photo_url:
            conn.execute(
                "UPDATE venues SET cover_photo_url=? WHERE id=?",
                (photo_url, vid)
            )
            conn.commit()
            print(f'OK ({photo_url[:60]}...)')
            updated += 1
        else:
            print('no photo found')
            failed += 1

        time.sleep(0.5)

    conn.close()
    print(f'\nDone. Updated: {updated}, Failed/skipped: {failed}')


if __name__ == '__main__':
    main()
