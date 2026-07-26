"""
Agent settings API routes.

Reads and updates the single global agent_settings row that controls
the assistant's behaviour: reply mode (automatic/draft/disabled),
pause state, and the AI disclosure message.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from supabase_client import supabase

router = APIRouter(prefix="/api/settings", tags=["settings"])

VALID_MODES = {"automatic", "draft", "disabled"}


class SettingsUpdate(BaseModel):
    reply_mode: str
    is_paused: bool
    disclosure_message: str


def _get_settings_row():
    result = supabase.table("agent_settings").select("*").limit(1).execute()
    return result.data[0] if result.data else None


@router.get("")
def get_settings():
    """Return the current agent settings."""
    row = _get_settings_row()
    if not row:
        raise HTTPException(404, "Agent settings not found. Seed the row first.")
    return row


@router.put("")
def update_settings(payload: SettingsUpdate):
    """Update reply mode, pause state, and disclosure message."""
    if payload.reply_mode not in VALID_MODES:
        raise HTTPException(400, f"Invalid reply_mode: {payload.reply_mode}")

    row = _get_settings_row()
    if not row:
        raise HTTPException(404, "Agent settings not found.")

    updated = (
        supabase.table("agent_settings")
        .update({
            "reply_mode": payload.reply_mode,
            "is_paused": payload.is_paused,
            "disclosure_message": payload.disclosure_message,
            "updated_at": "now()",
        })
        .eq("id", row["id"])
        .execute()
    )
    return updated.data[0]