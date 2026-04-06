#!/usr/bin/env bash
# Cron setup (add via: crontab -e):
# 0 3 * * * cd /root/food-concierge && bash scripts/daily_classify.sh >> logs/classify.log 2>&1

set -e
cd "$(dirname "$0")/.."
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting daily classification..."
python3 scripts/classify_dishes.py --db food_concierge.db
python3 scripts/backfill_dish_tables.py
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Daily classification complete."
