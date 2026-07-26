"""
Enock WhatsApp AI Assistant — Backend (Phase 2)
FastAPI app with health + database connectivity endpoints.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from supabase_client import supabase

app = FastAPI(title="Enock WhatsApp AI Assistant API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health_check():
    """Basic liveness check for the API itself."""
    return {"status": "ok", "service": "enock-whatsapp-ai-backend"}

@app.get("/api/db-health")
def db_health_check():
    """
    Confirms the backend can reach Supabase by selecting from
    agent_settings. Uses the service role key, so RLS is bypassed.
    """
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