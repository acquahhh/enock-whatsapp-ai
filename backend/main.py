"""
Enock WhatsApp AI Assistant — Backend (Phase 3)
FastAPI app with health, DB health, and a local AI test endpoint.

The /api/assistant/test endpoint runs the full assistant brain
(embed -> search approved knowledge -> safety screen -> generate/escalate)
WITHOUT any WhatsApp integration, so we can validate behaviour locally.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from supabase_client import supabase
from assistant import process_message

app = FastAPI(title="Enock WhatsApp AI Assistant API")

app.add_middleware(
    CORSMiddleware,
allow_origins=["http://localhost:5173", "http://localhost:5174"],    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    """Basic liveness check for the API itself."""
    return {"status": "ok", "service": "enock-whatsapp-ai-backend"}


@app.get("/api/db-health")
def db_health_check():
    """Confirms the backend can reach Supabase."""
    try:
        result = supabase.table("agent_settings").select("*").execute()
        return {
            "status": "ok",
            "database": "connected",
            "agent_settings_rows": len(result.data),
        }
    except Exception as exc:
        return {
            "status": "error",
            "database": "unreachable",
            "detail": str(exc),
        }


# ---- Local AI test endpoint (no WhatsApp) --------------------------

class TestMessageRequest(BaseModel):
    """Body for the assistant test endpoint."""
    message: str


@app.post("/api/assistant/test")
def assistant_test(payload: TestMessageRequest):
    """
    Run a single message through the assistant brain and return the
    full decision (action, reply, reason, matched knowledge).
    This is for local testing only — it does not send anything to WhatsApp.
    """
    result = process_message(payload.message)
    return result