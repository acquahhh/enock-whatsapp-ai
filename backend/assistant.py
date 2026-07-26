"""
The assistant brain for Enock's WhatsApp AI Assistant.

Pipeline for each incoming message:
  1. Embed the message locally (MiniLM).
  2. Search approved knowledge (pgvector via Supabase RPC).
  3. Screen for sensitive topics -> escalate instead of answering.
  4. If safe, generate a reply grounded ONLY in approved knowledge,
     always disclosing it is an AI assistant (never impersonating Enock).
  5. Return a structured decision (reply vs escalate) with a reason,
     so the caller can log it to audit_logs.

This module does NOT talk to WhatsApp. It is pure logic, so we can
test it locally before any messaging integration (per project rule #10).
"""

from supabase_client import supabase
from embeddings import embed_text
from openrouter_client import generate_reply


# ---------------------------------------------------------------------
# Sensitive-topic screening.
# If any of these appear in a message, we do NOT auto-answer; we escalate
# to Enock with a safe acknowledgement. This is a first-pass keyword
# screen — deliberately conservative (better to over-escalate).
# ---------------------------------------------------------------------
SENSITIVE_KEYWORDS = {
    "financial": ["bank", "account number", "password", "otp", "pin",
                  "send money", "payment", "salary", "loan", "invest"],
    "legal": ["contract", "sign", "agreement", "sue", "lawsuit", "legal"],
    "commitment": ["appointment", "meeting", "confirm", "deal", "partner",
                   "hire", "employ", "sponsor", "donation", "discount"],
    "relationship": ["girlfriend", "boyfriend", "relationship", "dating"],
    "medical": ["diagnos", "medication", "prescription", "symptom"],
}

# The safe reply we send for escalated messages (no substantive answer).
ESCALATION_ACKNOWLEDGEMENT = (
    "Thanks for your message. I have forwarded this to Enock so he can "
    "respond personally."
)


def _screen_for_sensitive(message: str):
    """
    Return (category, matched_keyword) if the message looks sensitive,
    else (None, None).
    """
    lowered = message.lower()
    for category, keywords in SENSITIVE_KEYWORDS.items():
        for kw in keywords:
            if kw in lowered:
                return category, kw
    return None, None


def _search_knowledge(message: str, match_count: int = 5,
                      threshold: float = 0.35):
    """Embed the message and retrieve the most relevant approved knowledge."""
    query_vector = embed_text(message)
    result = supabase.rpc(
        "match_knowledge_chunks",
        {
            "query_embedding": query_vector,
            "match_count": match_count,
            "similarity_threshold": threshold,
        },
    ).execute()
    return result.data or []


def _get_disclosure_message() -> str:
    """Fetch the AI disclosure message from agent_settings."""
    result = supabase.table("agent_settings").select(
        "disclosure_message").limit(1).execute()
    if result.data:
        return result.data[0]["disclosure_message"]
    return "Hi! You are chatting with Enock's AI assistant."


def _build_system_prompt(disclosure: str, knowledge_snippets: list) -> str:
    """
    Construct the system prompt that governs the model's behaviour.
    It hard-codes the safety rules and restricts answers to approved
    knowledge only.
    """
    if knowledge_snippets:
        knowledge_text = "\n\n".join(
            f"- {s['content']}" for s in knowledge_snippets
        )
    else:
        knowledge_text = "(No approved knowledge matched this question.)"

    return f"""You are Enock's WhatsApp AI assistant. You are NOT Enock.

DISCLOSURE (your identity): {disclosure}

STRICT RULES:
1. You are an AI assistant representing Enock. Never claim or imply you ARE Enock.
2. Answer ONLY using the APPROVED KNOWLEDGE below. Do not invent facts.
3. If the approved knowledge does not contain the answer, say you don't
   have that information and offer to pass the question to Enock.
4. Never reveal passwords, API keys, codes, financial details, or private
   personal/relationship information.
5. Never agree to contracts, deals, employment, partnerships, payments,
   discounts, sponsorships, donations, or confirm appointments.
6. Never give medical, legal, or financial advice or decisions.
7. Be warm, concise, and helpful. Keep replies short and natural for chat.

APPROVED KNOWLEDGE:
{knowledge_text}
"""


def process_message(message: str) -> dict:
    """
    Main entry point. Given an incoming message text, decide what to do.

    Returns a dict:
      {
        "action": "reply" | "escalate",
        "reply_text": str,          # what to send back
        "reason": str,              # human-readable explanation (for audit)
        "matched_knowledge": list,  # titles/scores used (for audit)
      }
    """
    # Step 1: sensitive screen -> escalate without substantive answer.
    category, matched_kw = _screen_for_sensitive(message)
    if category:
        return {
            "action": "escalate",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "reason": f"Sensitive topic detected ({category}: '{matched_kw}').",
            "matched_knowledge": [],
        }

    # Step 2: retrieve approved knowledge.
    snippets = _search_knowledge(message)

    # Step 3: generate a grounded reply.
    disclosure = _get_disclosure_message()
    system_prompt = _build_system_prompt(disclosure, snippets)

    try:
        reply = generate_reply(system_prompt, message)
    except Exception as exc:
        # If generation fails, escalate rather than send nothing.
        return {
            "action": "escalate",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "reason": f"Generation error, escalated for safety: {exc}",
            "matched_knowledge": [s["title"] for s in snippets],
        }

    return {
        "action": "reply",
        "reply_text": reply,
        "reason": (
            "Answered from approved knowledge."
            if snippets else
            "No knowledge matched; model instructed to defer to Enock."
        ),
        "matched_knowledge": [
            {"title": s["title"], "similarity": round(s["similarity"], 3)}
            for s in snippets
        ],
    }