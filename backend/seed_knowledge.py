"""
Seeds a couple of sample approved-knowledge entries WITH embeddings,
so we can test the search + reply pipeline before building the real
knowledge-management UI. Safe to re-run: it skips duplicates by title.
"""

from supabase_client import supabase
from embeddings import embed_text

SAMPLE_KNOWLEDGE = [
    {
        "category": "education_experience",
        "title": "Current studies",
        "content": (
            "Enock is a Software Engineering student at African Leadership "
            "University in Kigali, Rwanda. He focuses on full-stack "
            "development and building practical software products."
        ),
    },
    {
        "category": "software_projects",
        "title": "A & Tee Explore",
        "content": (
            "A & Tee Explore is a student group travel company Enock "
            "co-founded in Kigali. It organizes affordable group trips and "
            "travel experiences for students."
        ),
    },
]


def seed():
    for item in SAMPLE_KNOWLEDGE:
        # Skip if a document with this title already exists.
        existing = (
            supabase.table("knowledge_documents")
            .select("id")
            .eq("title", item["title"])
            .execute()
        )
        if existing.data:
            print(f"Skipping (exists): {item['title']}")
            continue

        # 1. Insert the document.
        doc = (
            supabase.table("knowledge_documents")
            .insert({
                "category": item["category"],
                "title": item["title"],
                "content": item["content"],
                "is_active": True,
            })
            .execute()
        )
        document_id = doc.data[0]["id"]

        # 2. Embed the content and insert as a single chunk.
        embedding = embed_text(item["content"])
        supabase.table("knowledge_chunks").insert({
            "document_id": document_id,
            "chunk_index": 0,
            "content": item["content"],
            "embedding": embedding,
        }).execute()

        print(f"Seeded: {item['title']}")


if __name__ == "__main__":
    seed()
    print("Done.")