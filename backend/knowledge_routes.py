"""
Knowledge management API routes.

Lets Enock add, edit, list, and delete approved knowledge documents.
Whenever content is created or changed, the embedding is regenerated
so semantic search stays accurate. Each document currently maps to a
single chunk (simple + sufficient for this knowledge base size).
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from supabase_client import supabase
from embeddings import embed_text

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


# Allowed categories (matches the project's knowledge categories).
VALID_CATEGORIES = {
    "personal_public",
    "education_experience",
    "a_and_tee_explore",
    "eduher_africa",
    "software_projects",
    "volunteer",
    "faq",
    "communication_style",
    "restricted_confidential",
}


class KnowledgeCreate(BaseModel):
    category: str
    title: str
    content: str


class KnowledgeUpdate(BaseModel):
    category: str
    title: str
    content: str
    is_active: bool = True


def _reembed_document(document_id: str, content: str) -> None:
    """Delete existing chunks for a doc and recreate one with a fresh embedding."""
    supabase.table("knowledge_chunks").delete().eq(
        "document_id", document_id).execute()

    embedding = embed_text(content)
    supabase.table("knowledge_chunks").insert({
        "document_id": document_id,
        "chunk_index": 0,
        "content": content,
        "embedding": embedding,
    }).execute()


@router.get("")
def list_knowledge():
    """Return all knowledge documents, newest first."""
    result = (
        supabase.table("knowledge_documents")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )
    return result.data


@router.post("")
def create_knowledge(payload: KnowledgeCreate):
    """Create a knowledge document and its embedding."""
    if payload.category not in VALID_CATEGORIES:
        raise HTTPException(400, f"Invalid category: {payload.category}")

    doc = (
        supabase.table("knowledge_documents")
        .insert({
            "category": payload.category,
            "title": payload.title,
            "content": payload.content,
            "is_active": True,
        })
        .execute()
    )
    document_id = doc.data[0]["id"]
    _reembed_document(document_id, payload.content)
    return doc.data[0]


@router.put("/{document_id}")
def update_knowledge(document_id: str, payload: KnowledgeUpdate):
    """Update a document and re-embed its content."""
    if payload.category not in VALID_CATEGORIES:
        raise HTTPException(400, f"Invalid category: {payload.category}")

    updated = (
        supabase.table("knowledge_documents")
        .update({
            "category": payload.category,
            "title": payload.title,
            "content": payload.content,
            "is_active": payload.is_active,
            "updated_at": "now()",
        })
        .eq("id", document_id)
        .execute()
    )
    if not updated.data:
        raise HTTPException(404, "Document not found")

    _reembed_document(document_id, payload.content)
    return updated.data[0]


@router.delete("/{document_id}")
def delete_knowledge(document_id: str):
    """Delete a document (its chunks cascade-delete via the FK)."""
    deleted = (
        supabase.table("knowledge_documents")
        .delete()
        .eq("id", document_id)
        .execute()
    )
    if not deleted.data:
        raise HTTPException(404, "Document not found")
    return {"deleted": True, "id": document_id}