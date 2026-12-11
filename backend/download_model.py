"""
Downloads the embedding model ahead of time.

The server runs this during its build, so the model is already on disk
when the backend starts. You can also run it on your own machine:
    python download_model.py
"""

from fastembed import TextEmbedding

from embeddings import MODEL_CACHE_DIR, MODEL_NAME

if __name__ == "__main__":
    TextEmbedding(model_name=MODEL_NAME, cache_dir=MODEL_CACHE_DIR)
    print(f"Model ready in {MODEL_CACHE_DIR}")
