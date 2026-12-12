"""
Conversation records API: lets Enock open anyone who texted the assistant,
read the whole back-and-forth, search every message and download a CSV.
Mounted behind the admin key in main.py.
"""

from fastapi import APIRouter, Query
from fastapi.responses import Response

import conversations

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
def list_conversations():
    return conversations.list_conversations()


@router.get("/search")
def search(q: str = Query(..., min_length=2, max_length=200)):
    return conversations.search_messages(q)


@router.get("/export.csv")
def export(contact_id: str | None = None):
    name = f"whatsapp-chat-{contact_id[:8]}.csv" if contact_id else "whatsapp-chats.csv"
    return Response(
        conversations.export_csv(contact_id),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/{contact_id}/messages")
def messages(contact_id: str, limit: int = Query(500, ge=1, le=5000)):
    return conversations.contact_messages(contact_id, limit)
