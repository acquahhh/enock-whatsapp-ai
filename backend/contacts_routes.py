"""
Contacts API routes.

Lists contacts and manages per-contact settings: human takeover
(AI stays silent) and exclusion from automatic replies.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from supabase_client import supabase

router = APIRouter(prefix="/api/contacts", tags=["contacts"])


class ContactSettingsUpdate(BaseModel):
    human_takeover: bool
    excluded_from_auto: bool


@router.get("")
def list_contacts():
    """
    Return all contacts joined with their settings.
    Contacts without a settings row default to both flags false.
    """
    contacts = (
        supabase.table("contacts")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )
    settings = supabase.table("contact_settings").select("*").execute()

    # Index settings by contact_id for quick lookup.
    settings_by_contact = {s["contact_id"]: s for s in settings.data}

    result = []
    for c in contacts.data:
        s = settings_by_contact.get(c["id"], {})
        result.append({
            "id": c["id"],
            "wa_id": c["wa_id"],
            "display_name": c["display_name"],
            "created_at": c["created_at"],
            "human_takeover": s.get("human_takeover", False),
            "excluded_from_auto": s.get("excluded_from_auto", False),
        })
    return result


@router.put("/{contact_id}/settings")
def update_contact_settings(contact_id: str, payload: ContactSettingsUpdate):
    """
    Upsert per-contact settings. Creates a settings row if none exists,
    otherwise updates it.
    """
    # Verify the contact exists.
    contact = (
        supabase.table("contacts").select("id").eq("id", contact_id).execute()
    )
    if not contact.data:
        raise HTTPException(404, "Contact not found")

    existing = (
        supabase.table("contact_settings")
        .select("*")
        .eq("contact_id", contact_id)
        .execute()
    )

    if existing.data:
        updated = (
            supabase.table("contact_settings")
            .update({
                "human_takeover": payload.human_takeover,
                "excluded_from_auto": payload.excluded_from_auto,
                "updated_at": "now()",
            })
            .eq("contact_id", contact_id)
            .execute()
        )
        return updated.data[0]

    created = (
        supabase.table("contact_settings")
        .insert({
            "contact_id": contact_id,
            "human_takeover": payload.human_takeover,
            "excluded_from_auto": payload.excluded_from_auto,
        })
        .execute()
    )
    return created.data[0]