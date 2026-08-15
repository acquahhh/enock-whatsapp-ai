"""
Simulates Meta WhatsApp webhook POST payloads and sends them to the
local webhook endpoint. Lets us test the full incoming pipeline
without a live WhatsApp account. Delete or keep for future testing.

Usage: python simulate_whatsapp.py "Your test message here"
"""

import sys
import json
import urllib.request

WEBHOOK_URL = "http://localhost:8000/api/whatsapp/webhook"

# Message text from the command line, or a default.
message_text = sys.argv[1] if len(sys.argv) > 1 else "What does Enock study?"


def build_payload(text: str) -> dict:
    """Construct a payload matching Meta's real webhook structure."""
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WHATSAPP_BUSINESS_ACCOUNT_ID",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "250700000000",
                                "phone_number_id": "PHONE_NUMBER_ID",
                            },
                            "contacts": [
                                {
                                    "profile": {"name": "Test Sender"},
                                    "wa_id": "250788123456",
                                }
                            ],
                            "messages": [
                                {
                                    "from": "250788123456",
                                    "id": "wamid.SIMULATED_" + str(hash(text))[:10],
                                    "timestamp": "1700000000",
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


payload = build_payload(message_text)

req = urllib.request.Request(
    WEBHOOK_URL,
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json"},
)

print(f"Sending simulated message: {message_text!r}\n")
response = urllib.request.urlopen(req)
result = json.loads(response.read().decode())
print(json.dumps(result, indent=2))