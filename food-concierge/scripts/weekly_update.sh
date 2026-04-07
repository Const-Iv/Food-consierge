#!/bin/bash
# Weekly update script for Food Concierge
# Runs every Sunday via cron: 0 3 * * 0 /root/food-concierge/scripts/weekly_update.sh

LOG="/root/food-concierge/logs/weekly_$(date +%Y%m%d).log"
mkdir -p /root/food-concierge/logs

echo "=== Weekly update started: $(date) ===" >> $LOG

# 1. Parse Telegram venue channels
echo "--- Telegram venue channels ---" >> $LOG
cd /root/food-concierge && python3 scripts/parse_tg_channels.py >> $LOG 2>&1

# 2. Parse news/blogger channels
echo "--- News channels ---" >> $LOG
python3 scripts/parse_news_channels.py >> $LOG 2>&1

# 3. Parse VK events
echo "--- VK events ---" >> $LOG
python3 scripts/parse_vk_events_v2.py >> $LOG 2>&1

# 4. Parse KudaGo events
echo "--- KudaGo events ---" >> $LOG
python3 scripts/parse_kudago.py >> $LOG 2>&1

# 5. Parse Timepad events
echo "--- Timepad events ---" >> $LOG
python3 scripts/parse_timepad.py >> $LOG 2>&1

# 6. Detect seasonal dishes
echo "--- Seasonal detection ---" >> $LOG
python3 scripts/detect_seasonal.py >> $LOG 2>&1

# 7. Generate venue wiki
echo "--- Wiki generation ---" >> $LOG
python3 scripts/generate_wiki.py >> $LOG 2>&1

# 8. Clean up expired events
echo "--- Clean expired events ---" >> $LOG
python3 -c "
import sqlite3, os
db = os.environ.get('DB_PATH', '/root/food-concierge/data/food_concierge.db')
conn = sqlite3.connect(db)
cur = conn.execute(\"UPDATE venue_events SET is_active=0 WHERE event_date < date('now', '-1 day') AND is_recurring=0\")
print(f'Deactivated {cur.rowcount} expired events')
conn.commit()
conn.close()
" >> $LOG 2>&1

# 9. Check for new venues in 2GIS (report only, no auto-import)
echo "--- New venue discovery ---" >> $LOG
cd /root/food-concierge && python3 scripts/check_new_venues.py >> $LOG 2>&1

# 10. Auto-deactivation candidates check
echo "--- Deactivation candidates ---" >> $LOG
python3 scripts/auto_deactivate.py >> $LOG 2>&1

# 11. Match Chibbis menus and cover photos (no AI needed)
echo "--- Chibbis menu sync ---" >> $LOG
python3 scripts/match_chibbis_venues.py --fetch-menus >> $LOG 2>&1

# 12. Classify any new dishes
echo "--- Dish classification ---" >> $LOG
python3 scripts/classify_dishes.py >> $LOG 2>&1

# 13. Refresh VK cover photos
echo "--- VK cover photos ---" >> $LOG
python3 scripts/fetch_cover_photos.py >> $LOG 2>&1

echo "=== Weekly update finished: $(date) ===" >> $LOG

# Keep only last 10 logs
ls -t /root/food-concierge/logs/weekly_*.log | tail -n +11 | xargs rm -f 2>/dev/null
