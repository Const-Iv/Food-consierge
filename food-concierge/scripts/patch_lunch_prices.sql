-- patch_lunch_prices.sql
-- Clear business_lunch prices that are outside the reasonable range (150-2000₽)
-- This is idempotent and safe to run multiple times

UPDATE venues
SET tags_json = json_patch(
    tags_json,
    json_object(
        'business_lunch',
        json_patch(
            json_extract(tags_json, '$.business_lunch'),
            json_object('price', NULL)
        )
    )
)
WHERE is_active = 1
  AND json_type(tags_json, '$.business_lunch') = 'object'
  AND json_extract(tags_json, '$.business_lunch.has_lunch') = 1
  AND json_extract(tags_json, '$.business_lunch.price') IS NOT NULL
  AND (
      CAST(json_extract(tags_json, '$.business_lunch.price') AS INTEGER) < 150
      OR CAST(json_extract(tags_json, '$.business_lunch.price') AS INTEGER) > 2000
  );
