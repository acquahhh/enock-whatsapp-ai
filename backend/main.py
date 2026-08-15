"""
Enock WhatsApp AI Assistant — Backend (Phase 3)
FastAPI app with health, DB health, and a local AI test endpoint.

The /api/assistant/test endpoint runs the full assistant brain
(embed -> search approved knowledge -> safety screen -> generate/escalate)
WITHOUT any WhatsApp integration, so we can validate behaviour locally.
"""

from escalations_routes import router as escalations_router
from drafts_routes import router as drafts_router
from settings_routes import router as settings_router
from fastapi import FastAPI, Request, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from knowledge_routes import router as knowledge_router
from contacts_routes import router as contacts_router

from whatsapp_config import WHATSAPP_VERIFY_TOKEN

from supabase_client import supabase
from assistant import process_message

app = FastAPI(title="Enock WhatsApp AI Assistant API")
app.include_router(knowledge_router)
app.include_router(settings_router)
app.include_router(contacts_router)
app.include_router(drafts_router)
app.include_router(escalations_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174"],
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

# ---- WhatsApp webhook verification (GET) ---------------------------

@app.get("/api/whatsapp/webhook")
def whatsapp_webhook_verify(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """
    Meta calls this to verify the webhook. It sends hub.mode='subscribe',
    our verify token, and a challenge string. If the token matches ours,
    we echo the challenge back as plain text to confirm ownership.
    """
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        # Meta expects the raw challenge string back, not JSON.
        return PlainTextResponse(content=hub_challenge)

    # Wrong token or mode -> reject.
    raise HTTPException(status_code=403, detail="Verification failed")

# ---- WhatsApp webhook receiver (POST) ------------------------------

@app.post("/api/whatsapp/webhook")
async def whatsapp_webhook_receive(request: Request):
    """
    Receives incoming WhatsApp messages from Meta. Parses the payload,
    runs the full handler pipeline (persist -> controls -> brain ->
    decide -> audit), and returns 200 quickly (Meta requires a fast 200,
    or it retries delivery).

    NOTE: Signature verification (X-Hub-Signature-256) will be added
    once a live app secret is available. For now we accept and process.
    """
    from whatsapp_handler import handle_incoming

    payload = await request.json()
    result = handle_incoming(payload)

    # Always return 200 so Meta doesn't retry, even if we ignored it.
    return {"received": True, "result": result}