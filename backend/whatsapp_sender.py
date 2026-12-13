"""
WhatsApp Cloud API sender.

Sends a text message to a WhatsApp user via Meta's Graph API.
Requires a live WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID.
Until a live account is connected, calls will fail at the network step
(expected) — the decision/persistence layers do not depend on this.
"""

import httpx
from whatsapp_config import (
    WHATSAPP_API_BASE,
    WHATSAPP_ACCESS_TOKEN,
    WHATSAPP_PHONE_NUMBER_ID,
)


# WhatsApp refuses a text longer than 4096 characters.
WHATSAPP_TEXT_LIMIT = 4096


def fit_whatsapp_limit(text: str) -> str:
    """Cut an over-long reply at the last space that fits, so it still sends."""
    if len(text) <= WHATSAPP_TEXT_LIMIT:
        return text
    cut = text[:WHATSAPP_TEXT_LIMIT - 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > WHATSAPP_TEXT_LIMIT // 2 else cut).rstrip() + "…"


def send_text_message(
    to_wa_id: str,
    text: str,
    phone_number_id: str | None = None,
    reply_to: str | None = None,
) -> dict:
    """
    Send a plain text message to a WhatsApp user.
    phone_number_id is the business number to send from. Pass the number
    that received the message; it falls back to WHATSAPP_PHONE_NUMBER_ID.
    reply_to is the WhatsApp id of a message to quote, so the reply shows
    tagged to that message in the chat.
    Returns a dict describing the outcome.
    """
    sender_id = phone_number_id or WHATSAPP_PHONE_NUMBER_ID
    text = fit_whatsapp_limit(text)
    # Guard: if credentials are still placeholders, don't even try.
    if (
        not WHATSAPP_ACCESS_TOKEN
        or WHATSAPP_ACCESS_TOKEN.startswith("placeholder")
        or not sender_id
        or sender_id.startswith("placeholder")
    ):
        return {
            "sent": False,
            "reason": "WhatsApp credentials are placeholders (no live account yet).",
        }

    url = f"{WHATSAPP_API_BASE}/{sender_id}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    body = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "type": "text",
        "text": {"body": text},
    }
    # A phone number goes in "to". A business-scoped user ID (someone who
    # uses a WhatsApp username, e.g. "RW.1234...") goes in "recipient".
    if to_wa_id.isdigit():
        body["to"] = to_wa_id
    else:
        body["recipient"] = to_wa_id
    if reply_to:
        body["context"] = {"message_id": reply_to}

    try:
        resp = httpx.post(url, headers=headers, json=body, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        # Meta returns the sent message id under messages[0].id
        wa_message_id = None
        if "messages" in data and data["messages"]:
            wa_message_id = data["messages"][0].get("id")
        return {"sent": True, "wa_message_id": wa_message_id, "response": data}
    except httpx.HTTPStatusError as exc:
        return {
            "sent": False,
            "reason": f"HTTP {exc.response.status_code}: {exc.response.text}",
        }
    except Exception as exc:
        return {"sent": False, "reason": str(exc)}

def send_sticker_message(
    to_wa_id: str, media_id: str, phone_number_id: str | None = None
) -> dict:
    """Send a sticker (an uploaded WebP file's media id) to a WhatsApp user."""
    sender_id = phone_number_id or WHATSAPP_PHONE_NUMBER_ID
    if not WHATSAPP_ACCESS_TOKEN or not sender_id:
        return {"sent": False, "reason": "WhatsApp credentials are missing."}
    body = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "type": "sticker",
        "sticker": {"id": media_id},
    }
    if to_wa_id.isdigit():
        body["to"] = to_wa_id
    else:
        body["recipient"] = to_wa_id
    try:
        resp = httpx.post(
            f"{WHATSAPP_API_BASE}/{sender_id}/messages",
            headers={
                "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=30,
        )
        resp.raise_for_status()
        return {"sent": True, "response": resp.json()}
    except httpx.HTTPStatusError as exc:
        return {
            "sent": False,
            "reason": f"HTTP {exc.response.status_code}: {exc.response.text}",
        }
    except Exception as exc:
        return {"sent": False, "reason": str(exc)}
