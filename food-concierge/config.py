import os

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")

# Claude Proxy (management console)
CLAUDE_PROXY_BASE_URL = os.environ.get(
    "CLAUDE_PROXY_BASE_URL", "https://console.kubn8n.store/api/v1/claude"
)
CLAUDE_PROXY_API_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")

# SQLite
DB_PATH = os.environ.get("DB_PATH", "food_concierge.db")

# Venue filter
VENUE_RADIUS_KM = float(os.environ.get("VENUE_RADIUS_KM", "2.0"))

# Nominatim
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_USER_AGENT = os.environ.get("NOMINATIM_USER_AGENT", "FoodConcierge/1.0 (food-concierge-bot)")
DEFAULT_CITY = os.environ.get("DEFAULT_CITY", "Киров")

# RBAC
ADMIN_TELEGRAM_IDS = [
    int(x) for x in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(",") if x.strip()
]

# Proactive notifications
NOTIFICATION_ENABLED = os.environ.get("NOTIFICATION_ENABLED", "false").lower() == "true"
NOTIFICATION_HOUR = int(os.environ.get("NOTIFICATION_HOUR", "12"))

# Dashboard
DASHBOARD_PORT = int(os.environ.get("DASHBOARD_PORT", "8080"))
DASHBOARD_HOST = os.environ.get("DASHBOARD_HOST", "0.0.0.0")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")

# Cabinet (venue owner portal)
SESSION_SECRET = os.environ.get("SESSION_SECRET", "change-me-in-production")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(os.path.dirname(__file__), "uploads"))
SMS_API_KEY = os.environ.get("SMS_API_KEY", "")
SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "stub")
