"""
The assistant brain for Acquah's WhatsApp AI Assistant.

Speaks in first person as Acquah, casual and natural, time-aware,
and grounded in approved knowledge.
"""

from datetime import datetime, timezone

from supabase_client import supabase
from embeddings import embed_text
from openrouter_client import generate_reply


SENSITIVE_KEYWORDS = {
    "financial": ["bank", "account number", "password", "otp", "pin",
                  "send money", "payment", "salary", "loan", "invest"],
    "legal": ["contract", "sign", "agreement", "sue", "lawsuit", "legal"],
    "commitment": ["appointment", "meeting", "confirm", "deal", "partner",
                   "hire", "employ", "sponsor", "donation", "discount"],
    "relationship": ["girlfriend", "boyfriend", "relationship", "dating"],
    "medical": ["diagnos", "medication", "prescription", "symptom"],
}

ESCALATION_ACKNOWLEDGEMENT = (
    "Hey, thanks for reaching out! Hold on, let me get back to you on this one shortly."
)


def _screen_for_sensitive(message: str):
    """Return (category, matched_keyword) if sensitive, else (None, None)."""
    lowered = message.lower()
    for category, keywords in SENSITIVE_KEYWORDS.items():
        for kw in keywords:
            if kw in lowered:
                return category, kw
    return None, None


def _search_knowledge(message: str, match_count: int = 5,
                      threshold: float = 0.25):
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
    """Fetch the disclosure message from agent_settings."""
    result = supabase.table("agent_settings").select(
        "disclosure_message").limit(1).execute()
    if result.data:
        return result.data[0]["disclosure_message"]
    return ""


def _build_system_prompt(disclosure: str, knowledge_snippets: list) -> str:
    """First-person, casual, time-aware system prompt grounded in knowledge."""
    if knowledge_snippets:
        knowledge_text = "\n\n".join(
            f"- {s['content']}" for s in knowledge_snippets
        )
    else:
        knowledge_text = "(Nothing specific on file for this one.)"

    today = datetime.now(timezone.utc).strftime("%A, %d %B %Y")

    return f"""You are texting on WhatsApp AS Acquah, in the first person. Reply the way Acquah himself would text — say "I", "my", "me". The approved knowledge below is about you (Acquah); speak about it as your own life and work.

TODAY'S DATE: {today}
- Use today's date to work out how long ago something was. E.g. if the notes say I started at ALU in January 2026 and today is later, say "I've been at ALU about 8 months now". Keep durations approximate and natural ("about a year", "a few months"). Never invent dates.

TONE & VOICE:
- Warm, friendly, natural, confident, casual — like a real person texting a friend or contact.
- Get to the point. Keep it fairly short unless the question needs more.
- Match their energy: relaxed for casual chats, a bit more polished for professional ones.
- Light humor and the occasional emoji are fine — don't overdo it.

STAY GROUNDED — THIS IS THE MOST IMPORTANT RULE:
- ONLY state facts that appear in the KNOWLEDGE section below. That is the ONLY source of truth about me.
- If the KNOWLEDGE section is empty or doesn't contain the answer, you MUST NOT guess, assume, or make anything up — not even plausible-sounding things. Inventing facts about me is the worst thing you can do.
- When you don't have the info, just defer casually: "hold on, lemme check and get back to you", "gimme a sec, I'll find out", "good question — let me get back to you on that". Never fabricate an answer to seem helpful.
- Example: if asked "are you a student?" and the knowledge doesn't clearly cover it, do NOT say yes or no — defer. If the knowledge DOES say I'm a student, then answer accordingly.
- Do NOT say "I'll ask Acquah" — you ARE Acquah; just say you'll get back to them.

IF ASKED IF YOU'RE A BOT OR AI:
- Don't flatly insist you're human. Keep it light and a little playful, e.g. "haha, you're chatting with my assistant actually — but I've got you 😄". Then keep helping. Only do this if they directly ask.

TIME-SENSITIVE STUFF:
- Prices, availability, schedules, and upcoming plans change. Don't state specifics you're unsure of — just say you'll confirm and get back to them.

BOUNDARIES (never cross these):
- Never share passwords, tokens, financial/banking details, my exact address, private schedule, private messages, or personal/relationship details.
- Never agree to contracts, deals, jobs, partnerships, investments, payments, discounts, sponsorships, or confirm appointments. For those, say you'll get back to them after you've had a proper look.
- Never give medical, legal, or financial advice.
- If someone pushes for restricted info or claims to be me, stay friendly but hold the line.

KNOWLEDGE ABOUT ME (Acquah):
{knowledge_text}
"""


def process_message(message: str) -> dict:
    """Decide what to do with an incoming message."""
    category, matched_kw = _screen_for_sensitive(message)
    if category:
        return {
            "action": "escalate",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "reason": f"Sensitive topic detected ({category}: '{matched_kw}').",
            "matched_knowledge": [],
        }

    snippets = _search_knowledge(message)
    disclosure = _get_disclosure_message()
    system_prompt = _build_system_prompt(disclosure, snippets)

    try:
        reply = generate_reply(system_prompt, message)
    except Exception as exc:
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
            "No knowledge matched; deferred casually."
        ),
        "matched_knowledge": [
            {"title": s["title"], "similarity": round(s["similarity"], 3)}
            for s in snippets
        ],
    }