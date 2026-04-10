"""
Telegram WebApp initData HMAC-SHA256 validation + Dashboard RBAC.

See: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
from typing import Callable
from urllib.parse import parse_qs, unquote

from fastapi import Cookie, Header, HTTPException, Request
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired


# ── RBAC dependency ──────────────────────────────────────────────

# All valid dashboard roles, ordered by privilege.
VALID_ROLES = {"admin", "operator", "moderator", "analyst", "viewer", "user", "venue_owner"}

# ── Cabinet session cookies ──────────────────────────────────────

_SESSION_MAX_AGE = 30 * 24 * 3600  # 30 days in seconds


def _get_serializer() -> URLSafeTimedSerializer:
    from config import SESSION_SECRET
    return URLSafeTimedSerializer(SESSION_SECRET)


def create_session_cookie(user_id: int) -> str:
    """Sign and return a timed session token for the given user id."""
    return _get_serializer().dumps(user_id)


def read_session_cookie(token: str) -> int | None:
    """
    Verify and decode a session token.

    Returns the user id (int) on success, None on expired / invalid token.
    """
    try:
        user_id = _get_serializer().loads(token, max_age=_SESSION_MAX_AGE)
        return int(user_id)
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return None

# ── Admin password session ───────────────────────────────────────

_ADMIN_SESSION_SALT = "dashboard-admin-session"


def create_admin_session() -> str:
    """Create a signed token that grants admin access."""
    return _get_serializer().dumps("admin", salt=_ADMIN_SESSION_SALT)


def verify_admin_session(token: str) -> bool:
    """Return True if the token is a valid admin session cookie."""
    try:
        val = _get_serializer().loads(token, max_age=_SESSION_MAX_AGE, salt=_ADMIN_SESSION_SALT)
        return val == "admin"
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return False


# Viewer has implicit read-only access to all dashboard pages.
_VIEWER_READABLE_ROLES = {"admin", "operator", "moderator", "analyst", "viewer"}


def require_role(*allowed_roles: str) -> Callable:
    """
    FastAPI dependency factory.

    Returns a dependency that resolves the current dashboard user,
    checks their role against *allowed_roles*, and raises 403 on mismatch.

    User identification (checked in order):
      1. ``cabinet_session`` cookie  (venue owner portal — signed token)
      2. ``dashboard_user_id`` cookie  (set after login)
      3. ``X-Dashboard-User-Id`` header (for programmatic access)

    The ``viewer`` role always gets read-only access (GET requests only)
    regardless of the *allowed_roles* list.
    """
    allowed = set(allowed_roles)

    async def _check(
        request: Request,
        cabinet_session: str | None = Cookie(None),
        dashboard_user_id: str | None = Cookie(None),
        x_dashboard_user_id: str | None = Header(None),
    ) -> dict:
        # 0. Admin password session cookie (password-based login)
        admin_session = request.cookies.get("admin_session")
        if admin_session and verify_admin_session(admin_session):
            return {"user_id": 0, "role": "admin"}

        uid: int | None = None

        # 1. Cabinet session cookie (signed, timed)
        if cabinet_session:
            uid = read_session_cookie(cabinet_session)

        # 2. Plain dashboard_user_id cookie or header
        #    SECURITY: venue_owner role requires signed cabinet_session only —
        #    skip unsigned fallback to prevent auth bypass via forged cookie.
        if uid is None and "venue_owner" not in allowed:
            uid_raw = dashboard_user_id or x_dashboard_user_id
            if uid_raw:
                try:
                    uid = int(uid_raw)
                except (ValueError, TypeError):
                    raise HTTPException(status_code=401, detail="Invalid user id")

        if uid is None:
            raise HTTPException(status_code=401, detail="Dashboard authentication required")

        # Import here to avoid circular imports at module level
        from bot.db.queries import get_user_role

        role = await get_user_role(uid)

        # Admin always passes
        if role == "admin":
            return {"user_id": uid, "role": role}

        # Viewer gets read-only (GET) access to any dashboard page
        if role == "viewer" and request.method == "GET":
            return {"user_id": uid, "role": role}

        if role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{role}' is not permitted for this resource. "
                       f"Required: {', '.join(sorted(allowed))}",
            )

        return {"user_id": uid, "role": role}

    return _check


def validate_init_data(init_data: str, bot_token: str) -> dict | None:
    """
    Validate Telegram WebApp initData string using HMAC-SHA256.

    Returns parsed user dict on success, None on failure.

    Steps:
    1. Parse the query string.
    2. Extract and remove the 'hash' parameter.
    3. Sort remaining params alphabetically and build data_check_string.
    4. Compute HMAC-SHA256(secret_key, data_check_string) where
       secret_key = HMAC-SHA256("WebAppData", bot_token).
    5. Compare with provided hash.
    """
    if not init_data or not bot_token:
        return None

    try:
        parsed = parse_qs(init_data, keep_blank_values=True)
        # parse_qs returns lists; flatten
        flat = {k: v[0] for k, v in parsed.items()}

        received_hash = flat.pop("hash", None)
        if not received_hash:
            return None

        # Build data-check-string: sorted key=value pairs joined by \n
        data_check_string = "\n".join(
            f"{k}={v}" for k, v in sorted(flat.items())
        )

        # secret_key = HMAC-SHA256("WebAppData", bot_token)
        secret_key = hmac.new(
            b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256
        ).digest()

        # calculated_hash = HMAC-SHA256(secret_key, data_check_string)
        calculated_hash = hmac.new(
            secret_key, data_check_string.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            return None

        # Parse user JSON
        user_raw = flat.get("user")
        if user_raw:
            return json.loads(unquote(user_raw))

        return flat  # fallback: return all validated fields

    except Exception:
        return None
