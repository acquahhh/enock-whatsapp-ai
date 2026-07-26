"""
Enock WhatsApp AI Assistant — Backend (Phase 1)
FastAPI app with a health endpoint and CORS enabled
so the local frontend (localhost:5173) can call it.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Enock WhatsApp AI Assistant API")

# Allow the Vite dev server to call this backend during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    """Simple health endpoint the frontend pings to confirm connectivity."""
    return {"status": "ok", "service": "enock-whatsapp-ai-backend"}