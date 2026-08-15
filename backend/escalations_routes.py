"""
Escalation queue API routes.

Lists flagged/sensitive messages awaiting Acquah's personal attention,
and lets him mark them resolved or dismissed. This is the review side
of the safety escalation system.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from supabase_client import supabase

router = APIRouter(prefix="/api/escalations", tags=["escalations"])


class ResolveRequest(BaseModel):
    status: str  # 'resolved' | 'dismissed'


@router.get("")
def list_escalations():
    """
    Return pending escalations, enriched with the contact's name and
    the flagged message text so Acquah can review each in context.
    """
    escalations = (
        supabase.table("escalation_queue")
        .select("*")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute()
    )

    result = []
    for e in escalations.data:
        # Contact info.
        contact = (
            supabase.table("contacts")
            .select("wa_id, display_name")
            .eq("id", e["contact_id"])
            .execute()
        )
        c = contact.data[0] if contact.data else {}

        # The flagged message text.
        message = (
            supabase.table("messages")
            .select("body, created_at")
            .eq("id", e["message_id"])
            .execute()
        )
        m = message.data[0] if message.data else {}

        result.append({
            "id": e["id"],
            "reason": e["reason"],
            "status": e["status"],
            "created_at": e["created_at"],
            "contact_id": e["contact_id"],
            "contact_name": c.get("display_name"),
            "contact_wa_id": c.get("wa_id"),
            "message_body": m.get("body"),
        })
    return result


@router.put("/{escalation_id}")
def resolve_escalation(escalation_id: str, payload: ResolveRequest):
    """Mark an escalation resolved or dismissed."""
    if payload.status not in {"resolved", "dismissed"}:
        raise HTTPException(400, "status must be 'resolved' or 'dismissed'")

    updated = (
        supabase.table("escalation_queue")
        .update({
            "status": payload.status,
            "resolved_at": "now()",
        })
        .eq("id", escalation_id)
        .execute()
    )
    if not updated.data:
        raise HTTPException(404, "Escalation not found")
    return updated.data[0]