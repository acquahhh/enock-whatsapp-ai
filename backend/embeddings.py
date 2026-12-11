"""
Local embeddings for the all-MiniLM-L6-v2 model (384-dimensional vectors,
matching knowledge_chunks.embedding). No API, no quota, no cost.

By default this uses fastembed, which runs the same model through ONNX
Runtime. It needs far less memory than PyTorch, so the backend fits on a
small free server (about 512 MB of RAM).

To go back to the old sentence-transformers library on your own machine,
set EMBEDDING_BACKEND=sentence-transformers and install it with
"pip install sentence-transformers".

The model loads once, on first import, and is reused for every call.
"""

import os

from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "fastembed").strip().lower()

# Where fastembed keeps the downloaded model. On the server, the build step
# downloads it here (see download_model.py) so startup does not have to.
MODEL_CACHE_DIR = os.getenv(
    "FASTEMBED_CACHE_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".model_cache"),
)


def _load_model():
    if EMBEDDING_BACKEND == "sentence-transformers":
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer("all-MiniLM-L6-v2")
        return lambda text: model.encode(text, normalize_embeddings=True).tolist()

    from fastembed import TextEmbedding

    model = TextEmbedding(model_name=MODEL_NAME, cache_dir=MODEL_CACHE_DIR)
    # fastembed already returns normalised vectors for this model.
    return lambda text: next(iter(model.embed([text]))).tolist()


# Loaded once when this module is first imported.
_encode = _load_model()


def embed_text(text: str) -> list[float]:
    """
    Turn a single piece of text into a 384-dim embedding vector.
    Returns a plain Python list (JSON/DB friendly).
    """
    return [float(x) for x in _encode(text)]
