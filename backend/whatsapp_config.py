"""
WhatsApp Cloud API configuration loader.

Loads credentials from environment variables. The verify token is a
secret string WE choose (used for the webhook handshake). The access
token and phone number ID come from the Meta account and are placeholders
until a live WhatsApp Business account is connected.
"""

import os
from dotenv import load_dotenv

load_dotenv()

WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")

# The verify token must exist for the webhook handshake to work.
if not WHATSAPP_VERIFY_TOKEN:
    raise RuntimeError(
        "WHATSAPP_VERIFY_TOKEN is not set. Put it in backend/.env when "
        "running locally, or in your host's environment settings when deployed."
    )

# Graph API base URL for sending messages (used later).
WHATSAPP_API_BASE = "https://graph.facebook.com/v21.0"