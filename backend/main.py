"""
Enock WhatsApp AI Assistant — Backend
FastAPI app: health, DB health, assistant test, WhatsApp webhook,
and routers for knowledge, settings, contacts, drafts, escalations.
"""

import json
import os

from fastapi import FastAPI, Request, Query, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from supabase_client import supabase
from assistant import process_message
from whatsapp_config import WHATSAPP_VERIFY_TOKEN
from security import require_admin, whatsapp_signature_ok

from knowledge_routes import router as knowledge_router
from settings_routes import router as settings_router
from contacts_routes import router as contacts_router
from drafts_routes import router as drafts_router
from escalations_routes import router as escalations_router
from conversations_routes import router as conversations_router
from learning_routes import router as learning_router

app = FastAPI(title="Enock WhatsApp AI Assistant API")

# Which websites may call this API from a browser. Locally that is the Vite
# dev server. When deployed, set ALLOWED_ORIGINS to the dashboard's URL
# (several URLs can be separated by commas).
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Every dashboard route needs the admin key (see security.py).
_admin_only = [Depends(require_admin)]
app.include_router(knowledge_router, dependencies=_admin_only)
app.include_router(settings_router, dependencies=_admin_only)
app.include_router(contacts_router, dependencies=_admin_only)
app.include_router(drafts_router, dependencies=_admin_only)
app.include_router(escalations_router, dependencies=_admin_only)
app.include_router(conversations_router, dependencies=_admin_only)
app.include_router(learning_router, dependencies=_admin_only)


# Public on purpose: the host calls it to check the server is up.
@app.api_route("/api/health", methods=["GET", "HEAD"])
def health_check():
    """Basic liveness check for the API itself."""
    return {"status": "ok", "service": "enock-whatsapp-ai-backend"}


# Public on purpose: an uptime pinger can call this every few minutes. It
# makes one tiny database read, so Supabase's free plan does not pause the
# project during quiet weeks. It returns no data.
@app.api_route("/api/keepalive", methods=["GET", "HEAD"])
def keepalive():
    try:
        supabase.table("agent_settings").select("id").limit(1).execute()
    except Exception:
        raise HTTPException(status_code=503, detail="Database unreachable")
    return {"status": "ok"}


@app.get("/api/db-health", dependencies=_admin_only)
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


@app.post("/api/assistant/test", dependencies=_admin_only)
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

    raw_body = await request.body()
    if not whatsapp_signature_ok(
        raw_body, request.headers.get("X-Hub-Signature-256")
    ):
        raise HTTPException(status_code=403, detail="Bad signature")

    payload = json.loads(raw_body)

    # Skip messages we've already seen (Meta re-deliveries).
    if _already_processed(payload):
        return {"received": True, "duplicate": True}

    # Process in the background so we can return 200 right away.
    background_tasks.add_task(handle_incoming, payload)

    return {"received": True}