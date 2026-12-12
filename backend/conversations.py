"""
Conversation records for the dashboard: every contact with their latest
message, the full back-and-forth with one contact, a search across all
messages, and a CSV export.

Kept free of FastAPI so it can be tested on its own; the routes live in
conversations_routes.py, behind the admin key like every dashboard route.
"""

import csv
import io

from supabase_client import supabase

MESSAGE_FIELDS = "id, contact_id, direction, sender, body, status, created_at"
PAGE = 1000  # Supabase returns at most 1000 rows per request


def list_conversations() -> list[dict]:
    """Every contact, newest activity first, with their latest message."""
    contacts = supabase.table("contacts").select("id, wa_id, display_name, created_at").execute().data or []
    result = []
    for c in contacts:
        latest = (
            supabase.table("messages")
            .select("body, direction, created_at", count="exact")
            .eq("contact_id", c["id"])
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        last = (latest.data or [None])[0]
        result.append({
            "contact_id": c["id"],
            "wa_id": c["wa_id"],
            "display_name": c.get("display_name"),
            "message_count": latest.count or 0,
            "last_message": last["body"] if last else None,
            "last_direction": last["direction"] if last else None,
            "last_at": last["created_at"] if last else c.get("created_at"),
        })
    result.sort(key=lambda r: r["last_at"] or "", reverse=True)
    return result


def contact_messages(contact_id: str, limit: int = 500) -> list[dict]:
    """The latest `limit` messages with one contact, oldest first."""
    rows = (
        supabase.table("messages")
        .select(MESSAGE_FIELDS)
        .eq("contact_id", contact_id)
        .order("created_at", desc=True)
        .limit(max(1, min(limit, 5000)))
        .execute()
        .data
        or []
    )
    return list(reversed(rows))


def search_pattern(query: str) -> str:
    """An ilike pattern that matches the words as typed (no wildcards)."""
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_messages(query: str, limit: int = 200) -> list[dict]:
    """Messages whose text contains `query`, newest first, with who sent them."""
    if len(query.strip()) < 2:
        return []
    rows = (
        supabase.table("messages")
        .select(MESSAGE_FIELDS)
        .ilike("body", search_pattern(query))
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
        or []
    )
    names = _contact_names({r["contact_id"] for r in rows})
    for r in rows:
        r["display_name"], r["wa_id"] = names.get(r["contact_id"], (None, None))
    return rows


def _contact_names(ids: set) -> dict:
    if not ids:
        return {}
    rows = supabase.table("contacts").select("id, wa_id, display_name").in_("id", list(ids)).execute().data or []
    return {r["id"]: (r.get("display_name"), r["wa_id"]) for r in rows}


def all_messages(contact_id: str | None = None) -> list[dict]:
    """Every message (or every message with one contact), oldest first."""
    rows, start = [], 0
    while True:
        query = supabase.table("messages").select(MESSAGE_FIELDS)
        if contact_id:
            query = query.eq("contact_id", contact_id)
        page = query.order("created_at").range(start, start + PAGE - 1).execute().data or []
        rows += page
        if len(page) < PAGE:
            return rows
        start += PAGE


def messages_csv(rows: list[dict], names: dict) -> str:
    """CSV text: one line per message, with who it was with."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["time", "contact", "number", "direction", "sent_by", "status", "message"])
    for r in rows:
        name, wa_id = names.get(r.get("contact_id"), (None, None))
        writer.writerow([
            r.get("created_at", ""), name or "", wa_id or "", r.get("direction", ""),
            r.get("sender", ""), r.get("status", ""), r.get("body") or "",
        ])
    return out.getvalue()


def export_csv(contact_id: str | None = None) -> str:
    rows = all_messages(contact_id)
    return messages_csv(rows, _contact_names({r["contact_id"] for r in rows}))
