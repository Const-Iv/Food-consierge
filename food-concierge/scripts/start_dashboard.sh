#!/bin/bash
# Start the Food Concierge admin dashboard (Jinja2 SSR) on port 8765
cd /root/food-concierge
exec python3 -m uvicorn dashboard.app:app --host 127.0.0.1 --port 8765
