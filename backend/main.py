"""
Enock WhatsApp AI Assistant — Backend
FastAPI app: health, DB health, assistant test, WhatsApp webhook,
and routers for knowledge, settings, contacts, drafts, escalations.
"""

from fastapi import FastAPI, Request, Query, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from supabase_client import supabase
from assistant import process_message
from whatsapp_config import WHATSAPP_VERIFY_TOKEN

from knowledge_routes import router as knowledge_router
from settings_routes import router as settings_router
from contacts_routes import router as contacts_router
from drafts_routes import router as drafts_router
from escalations_routes import router as escalations_router

app = FastAPI(title="Enock WhatsApp AI Assistant API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(knowledge_router)
app.include_router(settings_router)
app.include_router(contacts_router)
app.include_router(drafts_router)
app.include_router(escalations_router)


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
        return {"status": "error", "database": "unreachable", "detail": str(exc)}


# ---- Local AI test endpoint (no WhatsApp) --------------------------

class TestMessageRequest(BaseModel):
    message: str


@app.post("/api/assistant/test")
def assistant_test(payload: TestMessageRequest):
    """Run a single message through the assistant brain (local test only)."""
    return process_message(payload.message)


# ---- WhatsApp webhook verification (GET) ---------------------------

@app.get("/api/whatsapp/webhook")
def whatsapp_webhook_verify(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """Meta webhook verification handshake."""
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


# ---- WhatsApp webhook receiver (POST) ------------------------------

# Track recently-seen WhatsApp message IDs to skip duplicate deliveries.
_seen_message_ids: set[str] = set()
_seen_order: list[str] = []
_SEEN_LIMIT = 500


def _already_processed(payload: dict) -> bool:
    """
    Return True if this webhook's message ID was already handled.
    Meta sometimes re-delivers the same message; this prevents
    duplicate replies.
    """
    try:
        msg = payload["entry"][0]["changes"][0]["value"]["messages"][0]
        msg_id = msg["id"]
    except (KeyError, IndexError):
        return False  # not a user message; let handler decide

    if msg_id in _seen_message_ids:
        return True

    _seen_message_ids.add(msg_id)
    _seen_order.append(msg_id)
    # Keep the set bounded.
    if len(_seen_order) > _SEEN_LIMIT:
        oldest = _seen_order.pop(0)
        _seen_message_ids.discard(oldest)
    return False


@app.post("/api/whatsapp/webhook")
async def whatsapp_webhook_receive(request: Request,
                                   background_tasks: BackgroundTasks):
    """
    Receives incoming WhatsApp messages. Returns 200 immediately so Meta
    does not retry (retries caused duplicate replies), then processes the
    message in the background. Duplicate message IDs are skipped.
    """
    from whatsapp_handler import handle_incoming

    payload = await request.json()

    # Skip messages we've already seen (Meta re-deliveries).
    if _already_processed(payload):
        return {"received": True, "duplicate": True}

    # Process in the background so we can return 200 right away.
    background_tasks.add_task(handle_incoming, payload)

    return {"received": True}