"""
Learning from chats, without training a model.

Every message is already kept in Supabase. On top of that, after every
LEARN_EVERY_MESSAGES new messages with a person, the bot rereads its recent
chat with them and updates two things:

1. A short private note about that person (contact_memory). It is only ever
   put in front of the model when answering that same person, so what one
   person says is never shown in someone else's chat.
2. Suggested facts about Acquah, taken only from replies he typed himself.
   They go into knowledge_suggestions and wait for him to approve them in
   the dashboard. Only approved facts reach the shared knowledge base.

Needs docs/learning.sql to have been run once.
"""

import json
import os
import re
from datetime import datetime, timezone

from supabase_client import supabase
from openrouter_client import generate_reply
from persistence import get_or_create_conversation, get_recent_messages

LEARN_EVERY = int(os.getenv("LEARN_EVERY_MESSAGES", "10"))
LEARN_WINDOW = 40
MAX_SUMMARY = 1200
MAX_FACTS = 3

LEARN_PROMPT = """You keep short private notes for Acquah's WhatsApp assistant about ONE person he chats with. These notes are only ever used when chatting with this same person.

Current notes (may be empty):
{old}

Rewrite the notes using the chat below. At most 120 words, plain sentences:
- who they are to Acquah and what they usually talk about
- plans, promises or questions still open
- how they like to talk (language, tone)
Leave out health, money, passwords, ID or account numbers, sex, religion and politics.

Then list facts about Acquah himself that HIS OWN lines (starting "Acquah:") state plainly and that anyone could know, like where he studies or what he's working on. Never take a fact from "Them:" or "AI:" lines. Leave out anything private. Use an empty list if there's nothing.

Answer with JSON only:
{{"summary": "...", "facts_about_acquah": ["..."]}}"""


def get_memory(contact_id: str) -> str:
    """The bot's private notes about this person, or "" if none yet."""
    rows = supabase.table("contact_memory").select("summary").eq("contact_id", contact_id).execute().data
    return (rows[0].get("summary") or "") if rows else ""


def forget(contact_id: str) -> None:
    """Delete the bot's notes about this person. Their messages stay."""
    supabase.table("contact_memory").delete().eq("contact_id", contact_id).execute()


def _message_count(contact_id: str) -> int:
    result = (
        supabase.table("messages")
        .select("id", count="exact")
        .eq("contact_id", contact_id)
        .limit(1)
        .execute()
    )
    return result.count or 0


def transcript(rows: list[dict]) -> str:
    """The chat as lines a model can read, who said what. Unsent drafts are left out."""
    lines = []
    for r in rows:
        if r.get("status", "sent") != "sent" or not r.get("body"):
            continue
        if r.get("direction") == "inbound":
            who = "Them"
        elif r.get("sender") == "human":
            who = "Acquah"
        else:
            who = "AI"
        lines.append(f"{who}: {r['body']}")
    return "\n".join(lines)


def _parse(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    try:
        data = json.loads(cleaned[start:end + 1]) if start >= 0 else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def maybe_learn(contact_id: str) -> str:
    """
    Update the notes about this person when enough new messages came in.
    Returns what happened, for the logs.
    """
    total = _message_count(contact_id)
    rows = supabase.table("contact_memory").select("*").eq("contact_id", contact_id).execute().data
    old = rows[0] if rows else {}
    if total - (old.get("messages_learned") or 0) < LEARN_EVERY:
        return "not yet"

    conversation = get_or_create_conversation(contact_id)
    recent = get_recent_messages(conversation["id"], LEARN_WINDOW)
    chat = transcript(recent)
    if not chat:
        return "nothing to learn"
    data = _parse(generate_reply(LEARN_PROMPT.format(old=old.get("summary") or "(none)"), chat, []))
    summary = str(data.get("summary") or "").strip()[:MAX_SUMMARY]
    if not summary:
        return "model gave no notes"

    now = datetime.now(timezone.utc).isoformat()
    record = {"summary": summary, "messages_learned": total, "updated_at": now}
    if old:
        supabase.table("contact_memory").update(record).eq("contact_id", contact_id).execute()
    else:
        supabase.table("contact_memory").insert({"contact_id": contact_id, **record}).execute()

    # Facts only count when Acquah typed something himself in this window.
    facts = []
    if any(r.get("sender") == "human" for r in recent):
        facts = [str(f).strip()[:300] for f in (data.get("facts_about_acquah") or [])
                 if isinstance(f, str) and f.strip()][:MAX_FACTS]
    for fact in facts:
        seen = supabase.table("knowledge_suggestions").select("id").eq("content", fact).execute().data
        if not seen:
            supabase.table("knowledge_suggestions").insert(
                {"content": fact, "source_contact_id": contact_id}).execute()
    return f"notes updated, {len(facts)} fact(s) suggested"


def pending_suggestions() -> list[dict]:
    return (
        supabase.table("knowledge_suggestions")
        .select("id, content, created_at")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )


def decide_suggestion(suggestion_id: str, status: str) -> dict | None:
    rows = (
        supabase.table("knowledge_suggestions")
        .update({"status": status, "decided_at": datetime.now(timezone.utc).isoformat()})
        .eq("id", suggestion_id)
        .eq("status", "pending")
        .execute()
        .data
    )
    return rows[0] if rows else None
