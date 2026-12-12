"""
Dashboard routes for what the bot learns from chats (see learning.py).

- Suggested facts about Acquah wait here until he approves them. Approving
  one adds it to the knowledge base; rejecting it drops it.
- The bot's private notes about each person can be read or forgotten.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from knowledge_routes import VALID_CATEGORIES, KnowledgeCreate, create_knowledge
from learning import decide_suggestion, forget, get_memory, pending_suggestions

router = APIRouter(prefix="/api/learning", tags=["learning"])


class ApproveSuggestion(BaseModel):
    category: str = "personal_public"
    content: str | None = None  # an edited version, if he changed the wording


@router.get("/suggestions")
def list_suggestions():
    return pending_suggestions()


@router.post("/suggestions/{suggestion_id}/approve")
def approve_suggestion(suggestion_id: str, payload: ApproveSuggestion):
    if payload.category not in VALID_CATEGORIES:
        raise HTTPException(400, f"Invalid category: {payload.category}")
    suggestion = decide_suggestion(suggestion_id, "approved")
    if not suggestion:
        raise HTTPException(404, "Suggestion not found or already decided")
    content = (payload.content or suggestion["content"]).strip()
    title = content if len(content) <= 60 else content[:57].rstrip() + "..."
    return create_knowledge(KnowledgeCreate(category=payload.category, title=title, content=content))


@router.post("/suggestions/{suggestion_id}/reject")
def reject_suggestion(suggestion_id: str):
    if not decide_suggestion(suggestion_id, "rejected"):
        raise HTTPException(404, "Suggestion not found or already decided")
    return {"rejected": True, "id": suggestion_id}


@router.get("/memory/{contact_id}")
def read_memory(contact_id: str):
    return {"contact_id": contact_id, "summary": get_memory(contact_id)}


@router.delete("/memory/{contact_id}")
def forget_memory(contact_id: str):
    forget(contact_id)
    return {"forgotten": True, "contact_id": contact_id}
