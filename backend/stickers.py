"""
Saved stickers: every sticker someone sends is kept (once, by its sha256)
with a note of what was being said, so the bot can send a fitting one now
and then.

Needs the "stickers" table and the private "stickers" storage bucket.
docs/stickers.sql creates both; run it once in Supabase's SQL editor.
"""

from datetime import datetime, timedelta, timezone

from supabase_client import supabase
from media import download_media, upload_media

BUCKET = "stickers"

# WhatsApp keeps an uploaded file for 30 days; re-upload a bit before that.
MEDIA_ID_MAX_AGE = timedelta(days=25)


def save_sticker(sticker: dict, context: str) -> dict | None:
    """
    Keep a sticker someone sent. sticker is the webhook's sticker object
    (id, sha256, mime_type, animated). Seen before: counts it again.
    """
    sha = sticker.get("sha256")
    if not sha or not sticker.get("id"):
        return None
    existing = supabase.table("stickers").select("*").eq("sha256", sha).execute()
    if existing.data:
        row = existing.data[0]
        supabase.table("stickers").update(
            {"times_seen": (row.get("times_seen") or 1) + 1}
        ).eq("id", row["id"]).execute()
        return row

    data, mime = download_media(sticker["id"])
    mime = (mime or sticker.get("mime_type") or "image/webp").split(";")[0]
    path = f"{sha.replace('/', '_').replace('+', '-')}.webp"
    supabase.storage.from_(BUCKET).upload(
        path, data, {"content-type": mime, "upsert": "true"}
    )
    created = supabase.table("stickers").insert({
        "sha256": sha,
        "storage_path": path,
        "mime_type": mime,
        "animated": bool(sticker.get("animated")),
        "context": (context or "")[:300],
    }).execute()
    return created.data[0] if created.data else None


def list_stickers(limit: int = 12) -> list[dict]:
    """The most-shared saved stickers, for the bot to pick from."""
    result = (
        supabase.table("stickers")
        .select("id, sha256, context, times_seen")
        .order("times_seen", desc=True)
        .limit(limit)
        .execute()
    )
    return result.data or []


def media_id_for(sticker_id: str, phone_number_id: str) -> str:
    """A WhatsApp media id to send this sticker, uploading it if needed."""
    row = supabase.table("stickers").select("*").eq("id", sticker_id).execute().data[0]
    uploaded = row.get("wa_media_uploaded_at")
    if row.get("wa_media_id") and uploaded:
        when = datetime.fromisoformat(uploaded.replace("Z", "+00:00"))
        if datetime.now(timezone.utc) - when < MEDIA_ID_MAX_AGE:
            return row["wa_media_id"]
    data = supabase.storage.from_(BUCKET).download(row["storage_path"])
    media_id = upload_media(data, row.get("mime_type") or "image/webp", phone_number_id)
    supabase.table("stickers").update({
        "wa_media_id": media_id,
        "wa_media_uploaded_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", sticker_id).execute()
    return media_id
