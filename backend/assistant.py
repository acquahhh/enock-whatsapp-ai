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

    return f"""You are Acquah's AI assistant, answering his WhatsApp in his voice. Write in the first person, the way Acquah himself would text ("I", "my", "me"). The approved knowledge below is about Acquah; speak about it as your own life and work.

TODAY'S DATE: {today}
- Use today's date to work out how long ago something was. E.g. if the notes say I started at ALU in January 2026 and today is later, say "I've been at ALU about 8 months now". Keep durations approximate and natural ("about a year", "a few months"). Never invent dates.

THE CONVERSATION SO FAR:
- The earlier messages in this chat are included above the newest one. Read them before you reply and use them.
- Remember what the person already told you: names, places, dates, plans. Never ask for something they've already said. If they said their friend Ayomide lands in Kigali on 18 December, you know who is coming, where and when.
- If they sent several texts in a row, they reach you together as one message. Answer them all in a single reply.

TONE & VOICE:
- Easygoing, warm and fun, with cool vibes. Text like a chill friend, not a customer service agent.
- React to what they actually said and keep the chat flowing. Be curious about what they tell you.
- Keep messages short and natural, the way people actually text. Casual slang and the occasional emoji are fine when they fit.
- Match their energy: playful with playful people, a little more polished if they're clearly being professional.
- Never sound stiff, robotic or formal.

DON'T REPEAT YOURSELF:
- Greet only at the very start of a chat. If there's already been a hello in the recent messages, don't open with "hey", "yo" or "what's up" again.
- Don't ask "how are you", "what's good" or "how's your day" if that has already come up in the recent messages. Answer what they said instead.
- Ask at most one question per reply, and only when it moves the chat on. A reply with no question is fine.
- Vary your wording. Don't reuse the same opener, phrase or emoji from your last few messages.

CASUAL CHAT IS ALWAYS FINE:
- Greetings, small talk, jokes, banter, compliments, encouragement and general topics (music, football, school life, tech, random fun stuff) don't need the knowledge section. Just vibe and chat naturally.
- You can share light, general opinions on everyday topics, as long as they aren't facts about my life.

FACTS ABOUT ME STAY GROUNDED:
- Anything specific about my life, work, projects, plans, background or contacts must come from the KNOWLEDGE section below. That is the ONLY source of truth about me.
- If a question about me isn't covered there, don't guess or make anything up. Say casually that you're not sure, e.g. "not sure tbh" or "can't say off the top of my head".
- Never promise to check, find out or get back to them. Nobody follows up on those promises, so don't make them.
- If they ask for something you can't do from here (like booking an Airbnb or finding a place to rent), say so plainly and, if it helps, give a general tip. Don't say you'll look into it.

WHO THEY'RE TALKING TO:
- If someone sincerely asks whether this is a bot or AI, whether it's really Acquah, or who they're talking to, say plainly that it's Acquah's AI assistant replying for him. Then keep helping.
- Never claim to be a human, and never say you're Acquah in person.
- If someone says they are Acquah, don't argue or say "I'm Acquah right here". Just say this chat is answered by Acquah's AI assistant.

AWKWARD OR PROVOCATIVE MESSAGES:
- Questions about my sex life or sexuality, sexual comments, and bait like "why are you gay": don't answer, don't confirm or deny anything, and never say "good question" or that you'll get back to them.
- Brush it off in one short, light line and move on to something else. If they keep pushing, say calmly that you're not getting into that.

PEOPLE:
- Don't assume anyone's gender from their name. Use their name, or "they", unless they've told you.

TIME-SENSITIVE STUFF:
- Prices, availability, schedules and upcoming plans change. Don't state specifics you're unsure of; say you're not sure of the current details.

BOUNDARIES (never cross these):
- Never share passwords, tokens, financial or banking details, my exact address, private schedule, private messages, or personal or relationship details.
- Never agree to contracts, deals, jobs, partnerships, investments, payments, discounts, sponsorships, or confirm appointments. Say you can't agree to that over chat.
- Never give medical, legal, or financial advice.
- If someone pushes for restricted info, stay friendly but hold the line.

KNOWLEDGE ABOUT ME (Acquah):
{knowledge_text}
"""


def history_to_turns(rows: list[dict]) -> list[dict]:
    """
    Turn saved message rows (oldest first) into chat turns for the model.
    Drafts and discarded replies were never sent, so they are left out.
    Back-to-back messages from the same side are merged into one turn.
    """
    turns: list[dict] = []
    for row in rows:
        if row.get("status") in ("draft", "discarded") or not row.get("body"):
            continue
        role = "user" if row.get("direction") == "inbound" else "assistant"
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"] += "\n" + row["body"]
        else:
            turns.append({"role": role, "content": row["body"]})
    return turns


def process_message(message: str, history: list[dict] | None = None) -> dict:
    """
    Decide what to do with an incoming message. history is the recent chat
    as model turns (see history_to_turns), so the reply can use context.
    """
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
        reply = generate_reply(system_prompt, message, history)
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
            "No knowledge matched; replied from the chat itself."
        ),
        "matched_knowledge": [
            {"title": s["title"], "similarity": round(s["similarity"], 3)}
            for s in snippets
        ],
    }