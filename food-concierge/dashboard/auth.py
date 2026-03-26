"""
Telegram WebApp initData HMAC-SHA256 validation.

See: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
from urllib.parse import parse_qs, unquote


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
