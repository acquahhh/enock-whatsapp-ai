"""
Persistence layer for WhatsApp conversations.

Handles find-or-create for contacts and conversations, saving messages,
and writing audit logs. Uses the shared Supabase client (service role,
so RLS is bypassed for backend writes).
"""

from supabase_client import supabase


def get_or_create_contact(wa_id: str, display_name: str | None = None) -> dict:
    """
    Find a contact by their WhatsApp ID, or create one if new.
    Returns the contact row (dict).
    """
    existing = (
        supabase.table("contacts")
        .select("*")
        .eq("wa_id", wa_id)
        .execute()
    )
    if existing.data:
        return existing.data[0]

    created = (
        supabase.table("contacts")
        .insert({"wa_id": wa_id, "display_name": display_name})
        .execute()
    )
    return created.data[0]


def get_or_create_conversation(contact_id: str) -> dict:
    """
    Find the contact's active conversation, or create one.
    Returns the conversation row (dict).
    """
    existing = (
        supabase.table("conversations")
        .select("*")
        .eq("contact_id", contact_id)
        .eq("status", "active")
        .execute()
    )
    if existing.data:
        return existing.data[0]

    created = (
        supabase.table("conversations")
        .insert({"contact_id": contact_id, "status": "active"})
        .execute()
    )
    return created.data[0]


def save_message(
    conversation_id: str,
    contact_id: str,
    direction: str,       # 'inbound' | 'outbound'
    sender: str,          # 'contact' | 'ai' | 'human'
    body: str,
    wa_message_id: str | None = None,
    status: str = "sent",  # 'sent' | 'draft' | 'discarded'
) -> dict:
    """Save a single message row. Returns the saved message."""
    saved = (
        supabase.table("messages")
        .insert({
            "conversation_id": conversation_id,
            "contact_id": contact_id,
            "direction": direction,
            "sender": sender,
            "body": body,
            "wa_message_id": wa_message_id,
            "status": status,
        })
        .execute()
    )

    # Touch the conversation's last_message_at timestamp.
    supabase.table("conversations").update(
        {"last_message_at": "now()"}
    ).eq("id", conversation_id).execute()

    return saved.data[0]


def get_recent_messages(conversation_id: str, limit: int = 20) -> list[dict]:
    """
    Return the conversation's latest messages, oldest first, so the
    assistant can see what was just said.
    """
    result = (
        supabase.table("messages")
        .select("direction, sender, body, status, wa_message_id, created_at")
        .eq("conversation_id", conversation_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return list(reversed(result.data or []))


def write_audit_log(
    action: str,               # auto_replied | drafted | escalated | skipped | blocked
    decision_reason: str,
    contact_id: str | None = None,
    message_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    """Record why a decision was made, for accountability (rule #15)."""
    supabase.table("audit_logs").insert({
        "action": action,
        "decision_reason": decision_reason,
        "contact_id": contact_id,
        "message_id": message_id,
        "metadata": metadata,
    }).execute()