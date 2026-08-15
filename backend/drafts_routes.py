"""
Draft management API routes.

Lists pending AI-drafted replies and lets Enock approve (send), edit,
or discard them. Approving attempts to send via the WhatsApp Cloud API
(placeholder-guarded until a live account exists) and marks the draft sent.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from supabase_client import supabase
from persistence import write_audit_log
from whatsapp_sender import send_text_message

router = APIRouter(prefix="/api/drafts", tags=["drafts"])


class DraftEdit(BaseModel):
    body: str


@router.get("")
def list_drafts():
    """
    Return all pending draft messages, joined with contact info so the
    dashboard can show who each draft is for and the original question.
    """
    drafts = (
        supabase.table("messages")
        .select("*")
        .eq("status", "draft")
        .eq("direction", "outbound")
        .order("created_at", desc=True)
        .execute()
    )

    result = []
    for d in drafts.data:
        # Fetch the contact for display.
        contact = (
            supabase.table("contacts")
            .select("wa_id, display_name")
            .eq("id", d["contact_id"])
            .execute()
        )
        c = contact.data[0] if contact.data else {}

        # Fetch the most recent inbound message in this conversation
        # (the question that prompted the draft) for context.
        last_inbound = (
            supabase.table("messages")
            .select("body, created_at")
            .eq("conversation_id", d["conversation_id"])
            .eq("direction", "inbound")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        question = last_inbound.data[0]["body"] if last_inbound.data else None

        result.append({
            "id": d["id"],
            "body": d["body"],
            "created_at": d["created_at"],
            "contact_id": d["contact_id"],
            "conversation_id": d["conversation_id"],
            "contact_name": c.get("display_name"),
            "contact_wa_id": c.get("wa_id"),
            "question": question,
        })
    return result


@router.put("/{draft_id}")
def edit_draft(draft_id: str, payload: DraftEdit):
    """Edit a draft's text before approval."""
    updated = (
        supabase.table("messages")
        .update({"body": payload.body})
        .eq("id", draft_id)
        .eq("status", "draft")
        .execute()
    )
    if not updated.data:
        raise HTTPException(404, "Draft not found")
    return updated.data[0]


@router.post("/{draft_id}/approve")
def approve_draft(draft_id: str):
    """
    Approve a draft: send it via WhatsApp and mark it sent.
    (Send is placeholder-guarded until a live account is connected.)
    """
    draft = (
        supabase.table("messages")
        .select("*")
        .eq("id", draft_id)
        .eq("status", "draft")
        .execute()
    )
    if not draft.data:
        raise HTTPException(404, "Draft not found")
    d = draft.data[0]

    # Look up the recipient's wa_id.
    contact = (
        supabase.table("contacts")
        .select("wa_id")
        .eq("id", d["contact_id"])
        .execute()
    )
    wa_id = contact.data[0]["wa_id"] if contact.data else None

    send_result = send_text_message(wa_id, d["body"]) if wa_id else {
        "sent": False, "reason": "No contact wa_id."
    }

    # Mark as sent regardless (in dev, send is placeholder). In production
    # you might only mark sent on a successful send.
    supabase.table("messages").update(
        {"status": "sent", "sender": "human"}
    ).eq("id", draft_id).execute()

    write_audit_log(
        action="approved_sent",
        decision_reason="Draft approved and sent by admin.",
        contact_id=d["contact_id"],
        message_id=draft_id,
        metadata={"send_result": send_result},
    )

    return {"approved": True, "send_result": send_result}


@router.delete("/{draft_id}")
def discard_draft(draft_id: str):
    """Discard a draft (mark it discarded, don't send)."""
    updated = (
        supabase.table("messages")
        .update({"status": "discarded"})
        .eq("id", draft_id)
        .eq("status", "draft")
        .execute()
    )
    if not updated.data:
        raise HTTPException(404, "Draft not found")

    write_audit_log(
        action="draft_discarded",
        decision_reason="Draft discarded by admin.",
        message_id=draft_id,
    )
    return {"discarded": True}