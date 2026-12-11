"""
Access checks for the hosted backend.

1. Admin key: every dashboard route needs the header "X-Admin-Key" to match
   the ADMIN_API_KEY environment variable. Without this, anyone who found the
   backend URL could read your contacts or approve and send drafts.

2. WhatsApp signature: when WHATSAPP_APP_SECRET is set, each webhook POST must
   carry Meta's "X-Hub-Signature-256" header, signed with your app secret.
   This stops strangers from posting fake messages to the webhook.
"""

import hashlib
import hmac
import os

from dotenv import load_dotenv
from fastapi import Header, HTTPException

load_dotenv()

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")
WHATSAPP_APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")

if not ADMIN_API_KEY or ADMIN_API_KEY.startswith("choose-"):
    raise RuntimeError(
        "ADMIN_API_KEY is not set. Put a long random string in backend/.env "
        "when running locally, or in your host's environment settings when "
        "deployed. The dashboard asks for the same value."
    )


def require_admin(x_admin_key: str = Header(default="")) -> None:
    """FastAPI dependency: allow the request only with the right admin key."""
    if not hmac.compare_digest(x_admin_key.encode(), ADMIN_API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Missing or wrong admin key")


def whatsapp_signature_ok(raw_body: bytes, signature_header: str | None) -> bool:
    """
    Check Meta's X-Hub-Signature-256 header against the raw request body.
    If WHATSAPP_APP_SECRET is not set, the check is skipped (local testing).
    """
    if not WHATSAPP_APP_SECRET:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        WHATSAPP_APP_SECRET.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature_header[len("sha256="):], expected)
