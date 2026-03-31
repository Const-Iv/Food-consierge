# Menu Parsing: VK Source + КБЖУ Extraction

**Date:** 2026-03-31
**Status:** Approved

## Problem

Two gaps in the current menu parsing pipeline:

1. `parse_photo_menus.py` Vision prompt does not ask for weight/grams or nutritional data (КБЖУ), even though this information is often visible on menu photos.
2. Venues with neither Chibbis nor 2GIS photo menus have no fallback source — VK groups are common in Kirov restaurants and often contain full menu photos in albums or wall posts, but are not yet used.

## Source Priority (after this change)

| Priority | Source | Script | Condition |
|----------|--------|---------|-----------|
| 1 | 2GIS /tab/prices | `enrich_2gis_details.py` | Has 2GIS URL |
| 2 | Chibbis.ru | `parse_chibbis_menus.py` | Has chibbis_url in tags_json |
| 3 | 2GIS photo menu | `parse_photo_menus.py` | Has firm_id in VENUE_FIRM_IDS |
| 4 | VK group | `parse_vk_menus.py` (new) | `vk IS NOT NULL AND dishes_json empty` |

## Change 1: Extended Vision Prompt

**File:** `food-concierge/scripts/parse_photo_menus.py`

Extend the `items` schema in `extract_dishes_from_photo` prompt:

```json
{
  "name": "название",
  "price": цена_числом,
  "category": "категория",
  "weight_g": граммы_или_null,
  "kcal": ккал_или_null,
  "protein_g": null_или_число,
  "fat_g": null_или_число,
  "carbs_g": null_или_число,
  "tags": [],
  "allergens": []
}
```

Instruction to add: "Если видны граммы/вес — запиши в weight_g числом. Если видна таблица КБЖУ — заполни kcal, protein_g, fat_g, carbs_g. Иначе null."

The dishes already saved in DB via this script will not be retroactively updated (re-run the script with `--force` flag to refresh existing venues if needed).

## Change 2: New Script `parse_vk_menus.py`

**File:** `food-concierge/scripts/parse_vk_menus.py`

### Trigger condition
Only runs for venues where:
- `vk IS NOT NULL`
- `dishes_json IS NULL OR dishes_json = '[]'`

### Flow

```
venue with vk url
  → extract screen_name from vk.com/screen_name
  → VK API: groups.getById(group_id=screen_name) → get group_id (int)
  → Step A: photos.getAlbums(owner_id=-group_id)
      → filter albums: title matches /меню|прайс|цены|блюда|еда|food|price/i
      → for each matched album: photos.get(owner_id, album_id, photo_sizes=1)
          → pick largest photo size (type 'z' > 'y' > 'x')
          → download → base64
          → Claude Vision → dishes
  → if len(all_dishes) < 3:
      → Step B: wall.get(owner_id=-group_id, count=100)
          → filter posts: has photo attachments AND (text contains меню/прайс/цены OR no text filter)
          → for each post photo (max 20 photos total across all posts):
              → download → base64 → Claude Vision → dishes
  → deduplicate by name
  → save: dishes_json, menu_source_url=vk_url, menu_updated_at=now
```

### VK API details

- **groups.getById**: `group_id=screen_name, fields=id` — resolves screen_name to int ID
- **photos.getAlbums**: `owner_id=-{group_id}, need_system=0` — only real albums
- **photos.get**: `owner_id=-{group_id}, album_id={id}, photo_sizes=1, count=200`
- **wall.get**: `owner_id=-{group_id}, count=100, filter=owner`
- Token: `VK_ACCESS_TOKEN` env var (optional but recommended for rate limits)
- Rate limit: `asyncio.sleep(0.35)` between API calls (≤3 req/sec)

### Vision prompt

Reuses the same extended prompt as `parse_photo_menus.py` (with КБЖУ fields). The prompt function will be extracted to a shared location or duplicated — since both scripts are standalone, duplication is acceptable.

### DB write

```sql
UPDATE venues
SET dishes_json = ?,
    menu_source_url = ?,
    menu_updated_at = ?
WHERE id = ?
```

`SKIP_IF_HAS_DISHES = True` (same pattern as `parse_photo_menus.py`).

### CLI

```bash
python scripts/parse_vk_menus.py              # all eligible venues
python scripts/parse_vk_menus.py --venue-id 5 # single venue
python scripts/parse_vk_menus.py --dry-run    # no DB writes
```

## Out of Scope

- Retroactive re-parsing of venues already having dishes_json with the extended КБЖУ fields (can be done via `--force` flag separately)
- VK wall parsing for venues that already have dishes (not a gap-fill scenario)
- Instagram menu parsing

## Files Changed

| File | Change |
|------|--------|
| `scripts/parse_photo_menus.py` | Extend Vision prompt schema (weight_g, kcal, protein_g, fat_g, carbs_g) |
| `scripts/parse_vk_menus.py` | New script |
