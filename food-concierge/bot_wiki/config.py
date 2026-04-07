import os
from dotenv import load_dotenv

load_dotenv()

WIKI_BOT_TOKEN = os.getenv("WIKI_BOT_TOKEN", "")
CLAUDE_PROXY_URL = os.getenv("CLAUDE_PROXY_BASE_URL", "http://127.0.0.1:8001/api/v1/claude")
DB_PATH = os.getenv("DB_PATH", "food_concierge.db")
MAX_RADIUS_KM = 15.0
MAX_CANDIDATES = 30
RECENT_VISIT_DAYS = 14
