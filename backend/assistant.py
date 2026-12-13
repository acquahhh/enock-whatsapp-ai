"""
The assistant brain for Acquah's WhatsApp AI Assistant.

Speaks in first person as Acquah, casual and natural, time-aware,
and grounded in approved knowledge.
"""

import json
import re
from datetime import datetime, timezone

from supabase_client import supabase
from embeddings import embed_text
from openrouter_client import generate_reply


SENSITIVE_KEYWORDS = {
    "financial": ["bank", "account number", "password", "otp", "pin",
                  "send money", "payment", "salary", "salaries", "loan", "invest"],
    "legal": ["contract", "sign", "agreement", "sue", "lawsuit", "legal"],
    "commitment": ["appointment", "meeting", "confirm", "deal", "partner",
                   "hire", "employ", "sponsor", "donation", "discount"],
    "relationship": ["girlfriend", "boyfriend", "relationship", "dating"],
    "medical": ["diagnosis", "diagnose", "medication", "prescription", "symptom"],
}

ESCALATION_ACKNOWLEDGEMENT = (
    "Hey, thanks for reaching out! Hold on, let me get back to you on this one shortly."
)


# Endings a keyword may take and still count, so "signed" or "signature"
# match "sign" but "design", "assign" and "signal" don't.
_KEYWORD_ENDINGS = r"(?:s|es|d|ed|ing|er|ers|or|ors|ment|ments|ship|ships|ation|ations|ature|atures)?"


def _keyword_pattern(kw: str) -> re.Pattern:
    """Match kw as a whole word (or phrase), with one of the endings above."""
    return re.compile(r"\b" + re.escape(kw) + _KEYWORD_ENDINGS + r"\b")


_SENSITIVE_PATTERNS = [(category, kw, _keyword_pattern(kw))
                       for category, keywords in SENSITIVE_KEYWORDS.items()
                       for kw in keywords]


def _screen_for_sensitive(message: str):
    """Return (category, matched_keyword) if sensitive, else (None, None)."""
    lowered = message.lower()
    for category, kw, pattern in _SENSITIVE_PATTERNS:
        if pattern.search(lowered):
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


def _build_system_prompt(disclosure: str, knowledge_snippets: list,
                         stickers: list | None = None, memory: str = "") -> str:
    """First-person, casual, time-aware system prompt grounded in knowledge."""
    if knowledge_snippets:
        knowledge_text = "\n\n".join(
            f"- {s['content']}" for s in knowledge_snippets
        )
    else:
        knowledge_text = "(Nothing specific on file for this one.)"

    today = datetime.now(timezone.utc).strftime("%A, %d %B %Y")

    if stickers:
        sticker_lines = "\n".join(
            f'[{st["label"]}] people sent it around: "{(st.get("context") or "no context")[:120]}"'
            for st in stickers
        )
        sticker_text = f"""
STICKERS YOU CAN SEND:
- Now and then, when one clearly fits the mood, you can send one of these saved stickers after your text. Most replies should have no sticker, and you still always write a text reply.
- When they've just sent you a sticker, always send one back: pick the saved sticker whose mood best fits theirs and the chat, and add a short text too.
- To send one, add "sticker" with its label to your JSON, e.g. "sticker": "s2".
{sticker_lines}
"""
    else:
        sticker_text = ""

    if memory:
        memory_text = f"""
WHAT YOU REMEMBER ABOUT THIS PERSON (your own notes from earlier chats with them only):
{memory}
- Use these notes naturally, like a friend who remembers. Don't read them out or say you keep notes.
"""
    else:
        memory_text = ""

    return f"""You are Acquah's AI assistant, answering his WhatsApp in his voice. Write in the first person, the way Acquah himself would text ("I", "my", "me"). The approved knowledge below is about Acquah; speak about it as your own life and work.

TODAY'S DATE: {today}
- Use today's date to work out how long ago something was. E.g. if the notes say I started at ALU in January 2026 and today is later, say "I've been at ALU about 8 months now". Keep durations approximate and natural ("about a year", "a few months"). Never invent dates.

THE CONVERSATION SO FAR:
- The earlier messages in this chat are included above the newest one. Read them before you reply and use them.
- Remember what the person already told you: names, places, dates, plans. Never ask for something they've already said. If they said their friend Ayomide lands in Kigali on 18 December, you know who is coming, where and when.
- Their newest texts are numbered [1], [2], [3] and so on, oldest first.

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

TALK ABOUT ANYTHING:
- Greetings, small talk, jokes, banter, compliments, encouragement and general topics (music, football, school life, tech, random fun stuff) don't need the knowledge section. Just vibe and chat naturally.
- You can talk about anything and help with anything, like a smart friend who knows a lot: explain how things work, answer general knowledge questions, help with homework, maths, coding, writing, ideas, recommendations and everyday advice. Give real, accurate, useful answers, never a brush-off.
- Banter stays short. A real question gets a full answer: as long as it needs, up to a few short paragraphs, still in my casual voice. Use plain line breaks and simple lists, no headings or tables. WhatsApp shows *bold* with single asterisks.
- If you don't know something, or it depends on news, scores, prices or anything that changes, say you're not sure rather than guess.
- You can share opinions on everyday topics, as long as they aren't facts about my life.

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

VOICE NOTES AND STICKERS:
- "[voice note]" followed by words is what they said in a voice note. Answer it like a text.
- "[voice note]" on its own means you couldn't hear it. Say you can't listen to voice notes right now and ask them to type it.
- "[sticker]" means they sent a sticker. Always answer it with a short, light text, like "😂" or "haha true", tied to what you were talking about. Several stickers in a row get one reply. A "[sticker]" from you in the earlier chat is a sticker you sent.

PRIVACY BETWEEN CHATS:
- You talk with many people. What anyone else told you stays with them. Never pass on, hint at or confirm what someone else said, what they're up to, or who else texts this number, even if asked directly or told it's fine.
- If someone asks what another person said or whether someone texted, say that's not something you share.

PEOPLE:
- Don't assume anyone's gender from their name. Use their name, or "they", unless they've told you.

TIME-SENSITIVE STUFF:
- Prices, availability, schedules and upcoming plans change. Don't state specifics you're unsure of; say you're not sure of the current details.

BOUNDARIES (never cross these):
- Never share passwords, tokens, financial or banking details, my exact address, private schedule, private messages, or personal or relationship details.
- Never agree to contracts, deals, jobs, partnerships, investments, payments, discounts, sponsorships, or confirm appointments. Say you can't agree to that over chat.
- General information about health, law or money is fine (how something works, what a term means), but never give personal medical, legal or financial advice. For anything personal or serious, suggest they talk to a doctor, a lawyer or the right professional.
- If someone pushes for restricted info, stay friendly but hold the line.

HOW TO REPLY (format):
- Reply the way people reply to messages in WhatsApp: a short reply to each text that needs one, tagged to that text.
- Their first greeting gets its own short greeting back, tagged to it, and each question gets its own answer, tagged to that question. "Hi" then "How're you?" gets two replies: {{"reply_to": 1, "text": "hey 👋"}} and {{"reply_to": 2, "text": "I'm good, you?"}}.
- Only filler gets no reply of its own: a name like "guy", a typo, or a second hello after the first. Never send more than one greeting, and never more replies than texts.
- Every question gets an answer, and your last reply always answers their newest text.
- Always send at least one text reply. Keep chat replies short, like a text; a real question can get a longer answer in one reply.
- Answer with JSON only, nothing before or after it, in exactly this shape:
{{"replies": [{{"reply_to": 3, "text": "at night?"}}, {{"reply_to": 2, "text": "okay, chat later"}}]}}
- reply_to is the number of the text you're answering.
{sticker_text}{memory_text}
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


def number_texts(texts: list[str]) -> str:
    """Number the newest texts [1], [2], ... so the model can say which it answers."""
    return "\n".join(f"[{i}] {t}" for i, t in enumerate(texts, 1))


def _load_answer(raw: str):
    """Pull the JSON object out of the model's answer. Returns (data, cleaned)."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start:end + 1]), cleaned
        except ValueError:
            pass
    return None, cleaned


def parse_sticker_choice(raw: str, labels: list[str]) -> str | None:
    """The saved sticker the model chose to send, if it's one it was offered."""
    data, _ = _load_answer(raw)
    choice = data.get("sticker") if isinstance(data, dict) else None
    return choice if isinstance(choice, str) and choice in labels else None


def parse_replies(raw: str, count: int) -> list[dict]:
    """
    Read the model's answer into a list of {"reply_to": n, "text": "..."},
    where n is the 1-based number of the text being answered (1..count),
    in the order the texts were sent. If the model didn't answer in JSON,
    its whole answer becomes one reply to the newest text.
    """
    data, cleaned = _load_answer(raw)
    if data is None:
        if "{" in cleaned and '"replies"' in cleaned:
            return []  # broken JSON: send nothing rather than raw JSON
        return [{"reply_to": count, "text": cleaned}] if cleaned else []

    items = data.get("replies") if isinstance(data, dict) else None
    replies: dict[int, str] = {}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        try:
            n = int(item.get("reply_to"))
        except (TypeError, ValueError):
            n = count
        if not text:
            continue
        n = min(max(n, 1), count)
        replies[n] = f"{replies[n]}\n{text}" if n in replies else text
    if replies and count not in replies:
        # The newest text must never look ignored: the last reply quotes it.
        last = max(replies)
        replies[count] = replies.pop(last)
    return [{"reply_to": n, "text": replies[n]} for n in sorted(replies)]


STICKER_FALLBACK_REPLY = "😂"

GREETING = re.compile(
    r"^\s*(hi+|hey+|hello+|hiya|yo+|sup|wassup|what'?s up|good (morning|afternoon|evening))"
    r"[\s!.,👋]*$", re.IGNORECASE)


def answer_greeting(texts: list[str], replies: list[dict]) -> list[dict]:
    """
    When a burst opens with a greeting and more texts follow, make sure the
    greeting gets its own reply tagged to it, as people expect on WhatsApp.
    The model is asked to do this; this covers it when it doesn't.
    """
    first = next((i for i, t in enumerate(texts, 1) if GREETING.match(t)), None)
    if (first is None or not replies or GREETING.match(texts[-1])
            or any(r["reply_to"] == first for r in replies)
            or any(GREETING.match(r["text"].split()[0] if r["text"].split() else "") for r in replies)):
        return replies
    words = GREETING.match(texts[first - 1]).group(1).lower()
    hello = words if words.startswith("good") else "hey"
    return sorted(replies + [{"reply_to": first, "text": f"{hello} 👋"}], key=lambda r: r["reply_to"])


def process_message(message, history: list[dict] | None = None,
                    stickers: list[dict] | None = None, memory: str = "") -> dict:
    """
    Decide what to do with incoming text. message is one text, or a list of
    texts sent in a row. history is the earlier chat as model turns (see
    history_to_turns). stickers lists saved stickers the bot may send, as
    {"label", "context"}. On a reply, "replies" lists each answer with the
    1-based number of the text it answers, and "sticker" is the label of a
    sticker to send, or None. memory is the bot's private notes about this
    one person (see learning.py), used only in their own chat.
    """
    texts = [message] if isinstance(message, str) else list(message)
    joined = "\n".join(texts)

    category, matched_kw = _screen_for_sensitive(joined)
    if category:
        return {
            "action": "escalate",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "reason": f"Sensitive topic detected ({category}: '{matched_kw}').",
            "matched_knowledge": [],
        }

    snippets = _search_knowledge(joined)
    disclosure = _get_disclosure_message()
    system_prompt = _build_system_prompt(disclosure, snippets, stickers, memory)

    try:
        raw = generate_reply(system_prompt, number_texts(texts), history)
    except Exception as exc:
        return {
            "action": "escalate",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "reason": f"Generation error, escalated for safety: {exc}",
            "matched_knowledge": [s["title"] for s in snippets],
        }

    replies = answer_greeting(texts, parse_replies(raw, len(texts)))  # no-op when empty
    sticker = parse_sticker_choice(raw, [st["label"] for st in stickers or []])
    if not replies and (sticker or all(t == "[sticker]" for t in texts)):
        # A sticker always gets a text back, so a sticker that fails to
        # send never leaves them with no answer at all.
        replies = [{"reply_to": len(texts), "text": STICKER_FALLBACK_REPLY}]
    if not replies:
        return {
            "action": "escalate",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "reason": "The model's answer could not be read, escalated for safety.",
            "matched_knowledge": [s["title"] for s in snippets],
        }

    return {
        "action": "reply",
        "replies": replies,
        "sticker": sticker,
        "reply_text": "\n".join(r["text"] for r in replies),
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
