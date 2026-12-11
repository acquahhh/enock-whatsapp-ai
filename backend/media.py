"""
WhatsApp media helpers: download a file someone sent (sticker, voice note),
upload a file so it can be sent, and turn a voice note into text.

Voice notes are transcribed with Groq's free Whisper API when GROQ_API_KEY
is set. Without it, voice notes are still saved, but the bot can't hear
them and asks the person to type instead.
"""

import os

import httpx
from whatsapp_config import WHATSAPP_API_BASE, WHATSAPP_ACCESS_TOKEN

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")


def _auth() -> dict:
    return {"Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}"}


def _check(resp, step: str) -> None:
    """Raise with Meta's own error text, so the logs say what went wrong."""
    if resp.status_code >= 400:
        raise RuntimeError(f"{step} failed ({resp.status_code}): {resp.text[:300]}")


def download_media(media_id: str) -> tuple[bytes, str]:
    """Download a file someone sent. Returns (bytes, mime type)."""
    info = httpx.get(f"{WHATSAPP_API_BASE}/{media_id}", headers=_auth(), timeout=30)
    _check(info, "media lookup")
    meta = info.json()
    file = httpx.get(meta["url"], headers=_auth(), timeout=60, follow_redirects=True)
    _check(file, "media download")
    return file.content, meta.get("mime_type") or file.headers.get("content-type", "")


def upload_media(data: bytes, mime_type: str, phone_number_id: str) -> str:
    """Upload a file to WhatsApp so it can be sent. Returns its media id."""
    resp = httpx.post(
        f"{WHATSAPP_API_BASE}/{phone_number_id}/media",
        headers=_auth(),
        data={"messaging_product": "whatsapp", "type": mime_type},
        files={"file": ("file.webp" if "webp" in mime_type else "file", data, mime_type)},
        timeout=60,
    )
    _check(resp, "media upload")
    return resp.json()["id"]


def transcribe_audio(data: bytes, mime_type: str) -> str | None:
    """
    Turn a voice note into text with Groq's Whisper API.
    Returns None when no GROQ_API_KEY is set or the request fails.
    """
    if not GROQ_API_KEY:
        return None
    ext = "ogg" if "ogg" in mime_type else (mime_type.split("/")[-1].split(";")[0] or "ogg")
    try:
        resp = httpx.post(
            GROQ_TRANSCRIBE_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            data={"model": GROQ_MODEL, "response_format": "json"},
            files={"file": (f"voice.{ext}", data, mime_type.split(";")[0])},
            timeout=60,
        )
        resp.raise_for_status()
        text = (resp.json().get("text") or "").strip()
        return text or None
    except Exception as exc:
        print(f"[whatsapp] voice note could not be transcribed: {exc}", flush=True)
        return None
