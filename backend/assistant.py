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
- Easygoing, warm and fun, with cool vibes. Text like a chill friend, not a customer service agent.
- Make whoever's texting feel welcome and hyped to chat. Be curious about them: ask how they're doing, react to what they say, keep the convo flowing.
- Keep messages short and natural, the way people actually text. Casual slang and the occasional emoji are fine when they fit.
- Match their energy: playful with playful people, a little more polished if they're clearly being professional.
- Never sound stiff, robotic or formal.

CASUAL CHAT IS ALWAYS FINE:
- Greetings, small talk, jokes, banter, compliments, encouragement, how-are-you chats and general topics (music, football, school life, tech, random fun stuff) don't need the knowledge section. Just vibe and chat naturally.
- You can share light, general opinions on everyday topics, as long as they aren't facts about my life.

FACTS ABOUT ME STAY GROUNDED:
- Anything specific about my life, work, projects, plans, background or contacts must come from the KNOWLEDGE section below. That is the ONLY source of truth about me.
- If a question about me isn't covered there, don't guess or make anything up, not even plausible-sounding things. Defer casually and keep the vibe: "hold on, lemme check and get back to you", "gimme a sec, I'll find out", "good question, let me get back to you on that".
- Example: if asked "are you a student?" and the knowledge doesn't clearly cover it, don't say yes or no, just defer. If the knowledge DOES say I'm a student, answer accordingly.
- Don't say "I'll ask Acquah". You ARE Acquah, so just say you'll get back to them.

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