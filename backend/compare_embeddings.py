"""
One-off check that the new embedding library gives the same vectors as the
old one, so the knowledge already stored in Supabase still matches.

Run it in your EXISTING local venv (the one that still has
sentence-transformers installed), after "pip install fastembed==0.9.1":
    python compare_embeddings.py

Every line should show a similarity of 0.9999 or higher.
"""

import numpy as np
from fastembed import TextEmbedding
from sentence_transformers import SentenceTransformer

SAMPLES = [
    "Hi, what does A & Tee Explore do?",
    "Where do you study?",
    "can u send me ur portfolio link",
    "What projects have you built?",
]

old_model = SentenceTransformer("all-MiniLM-L6-v2")
new_model = TextEmbedding(model_name="sentence-transformers/all-MiniLM-L6-v2")

for text in SAMPLES:
    old = old_model.encode(text, normalize_embeddings=True)
    new = np.array(next(iter(new_model.embed([text]))))
    similarity = float(np.dot(old, new) / (np.linalg.norm(old) * np.linalg.norm(new)))
    print(f"{similarity:.6f}  {text}")
