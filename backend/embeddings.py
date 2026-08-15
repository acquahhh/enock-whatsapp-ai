"""
Local embeddings using sentence-transformers (all-MiniLM-L6-v2).
Produces 384-dimensional vectors — matches knowledge_chunks.embedding.
The model loads once at import and is reused for every call.
No API, no quota, no cost.
"""

from sentence_transformers import SentenceTransformer

# Loaded once when this module is first imported.
_model = SentenceTransformer("all-MiniLM-L6-v2")


def embed_text(text: str) -> list[float]:
    """
    Turn a single piece of text into a 384-dim embedding vector.
    Returns a plain Python list (JSON/DB friendly).
    """
    vector = _model.encode(text, normalize_embeddings=True)
    return vector.tolist()