"""
WhatsApp incoming-message handler.

Parses Meta's webhook payload, enforces controls (pause, exclusion,
human takeover, reply mode), runs the assistant brain, persists
everything to Supabase, sends replies via the Cloud API where
appropriate, and writes audit logs.
"""

import os
import re
import time
import traceback

from supabase_client import supabase
from assistant import process_message, history_to_turns, ESCALATION_ACKNOWLEDGEMENT
from persistence import (
    get_or_create_contact,
    get_or_create_conversation,
    get_recent_messages,
    save_message,
    write_audit_log,
)
from whatsapp_sender import send_text_message, send_sticker_message
from media import download_media, transcribe_audio
from stickers import save_sticker, list_stickers, media_id_for
from learning import get_memory, maybe_learn


# When someone sends several texts in a row, wait this many seconds after
# each one. If another text arrives in that time, the newest one takes over,
# so the bot answers the whole burst once instead of once per text.
REPLY_WAIT_SECONDS = float(os.getenv("REPLY_WAIT_SECONDS", "8"))

# Pause between replies when one burst gets several, so they arrive in order.
REPLY_GAP_SECONDS = 0.7

# The bot is offered a saved sticker only if none of its last this-many
# messages in the chat was a sticker, so stickers stay occasional.
STICKER_COOLDOWN = 10

# How many recent messages of the chat the model sees.
HISTORY_LIMIT = 20

# At most this many unanswered texts are answered together.
MAX_BURST = 10


def split_unanswered(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """
    Split recent messages (oldest first) into the earlier chat and the
    texts that came in after the last reply, which still need an answer.
    A draft counts as a reply, so a draft is not written twice.
    """
    cut = len(rows)
    while cut > 0 and rows[cut - 1].get("direction") == "inbound":
        cut -= 1
    unanswered = rows[cut:]
    if len(unanswered) > MAX_BURST:
        cut = len(rows) - MAX_BURST
    return rows[:cut], rows[cut:]


def arrived_while_replying(rows: list[dict], wa_message_id: str):
    """
    A text can arrive while the bot is still writing its answer to the texts
    before it. That answer is then saved after the new text, so the new text
    looks answered when it isn't. If the given text is the newest one from
    them and only the bot's own replies come after it, return (earlier chat,
    [that text]) so it still gets its own answer. Otherwise None.
    """
    index = next((i for i, r in enumerate(rows)
                  if r.get("direction") == "inbound"
                  and r.get("wa_message_id") == wa_message_id), None)
    if index is None:
        return None
    after = rows[index + 1:]
    if not after or any(r.get("direction") != "outbound" or r.get("sender", "ai") != "ai"
                        for r in after):
        return None
    return rows[:index] + after, [rows[index]]


def _newest_inbound_id(conversation_id: str) -> str | None:
    rows = get_recent_messages(conversation_id, MAX_BURST)
    inbound = [r for r in rows if r.get("direction") == "inbound"]
    return inbound[-1].get("wa_message_id") if inbound else None


def _voice_note_text(media: dict) -> str:
    """Download and transcribe a voice note into the text saved for it."""
    try:
        data, mime = download_media(media["id"])
        words = transcribe_audio(data, mime or media.get("mime_type", "audio/ogg"))
    except Exception as exc:
        print(f"[whatsapp] voice note could not be downloaded: {exc}", flush=True)
        words = None
    return f"[voice note] {words}" if words else "[voice note]"


def _sticker_options(recent: list[dict], answering_sticker: bool = False,
                     skip_sha: str | None = None) -> dict[str, dict]:
    """
    Saved stickers the bot may send now, by label (s1, s2...). The cooldown
    keeps stickers occasional, but a sticker sent to the bot can always get
    one back. The sticker they just sent is left out, so it isn't echoed.
    """
    if not answering_sticker and any(
            m.get("direction") == "outbound" and m.get("body") == "[sticker]"
            for m in recent[-STICKER_COOLDOWN:]):
        return {}
    try:
        rows = [r for r in list_stickers() if not skip_sha or r.get("sha256") != skip_sha]
    except Exception as exc:
        print(f"[whatsapp] saved stickers unavailable: {exc}", flush=True)
        return {}
    return {f"s{i}": row for i, row in enumerate(rows, 1)}


def _closest_sticker(options: dict[str, dict], recent: list[dict]) -> str | None:
    """
    The saved sticker whose context shares the most words with the last few
    messages, or the most-shared one if none match. Used when someone sent a
    sticker and the model didn't pick one to send back.
    """
    if not options:
        return None
    words = set(re.findall(r"[\w']+", " ".join(
        (m.get("body") or "").lower() for m in recent[-6:])))
    words -= {"sticker", "voice", "note"}

    def overlap(label):
        context = (options[label].get("context") or "").lower()
        return len(words & set(re.findall(r"[\w']+", context)))

    best = max(options, key=overlap)
    return best if overlap(best) else next(iter(options))


def owner_number() -> str:
    """Acquah's personal WhatsApp number from OWNER_WHATSAPP_NUMBER, digits only."""
    return re.sub(r"\D", "", os.getenv("OWNER_WHATSAPP_NUMBER", ""))


def forward_to_owner(parsed: dict, texts: list[str], reason: str) -> dict | None:
    """
    Send Acquah a copy of an escalated chat on his personal number, so he
    sees it without opening the dashboard. Does nothing when no number is
    set, or when the message came from that number itself.
    Meta only allows this free-text message within 24 hours of his number
    last texting the bot; outside that window the send fails and is logged.
    """
    owner = owner_number()
    if not owner or re.sub(r"\D", "", parsed["wa_id"]) == owner:
        return None
    sender = parsed.get("name") or "Someone"
    shown = f"+{parsed['wa_id']}" if parsed["wa_id"].isdigit() else parsed["wa_id"]
    said = "\n".join(texts)
    text = (f"⚠️ Escalated chat from {sender} ({shown}):\n\n{said}\n\n"
            f"Why: {reason}\nAnswer it in WhatsApp or on your dashboard.")
    result = send_text_message(owner, text, parsed["phone_number_id"])
    if result.get("sent"):
        _log("forwarded", parsed["wa_id"], "escalation sent to your personal number")
    else:
        _log("forward failed", parsed["wa_id"],
             "text the bot from your personal number to reopen the 24-hour window. "
             + result.get("reason", "")[:200])
    return result


def _log(event: str, wa_id: str, detail: str = "") -> None:
    """Print one short line that shows up in `fly logs` (number masked)."""
    masked = f"...{wa_id[-4:]}" if wa_id else "unknown"
    print(f"[whatsapp] {event} from {masked}" + (f": {detail}" if detail else ""), flush=True)


def parse_incoming(payload: dict) -> dict | None:
    """
    Extract essential fields from Meta's nested webhook payload.
    Returns {wa_id, name, kind, text, media, wa_message_id, phone_number_id}
    or None if it's not a text, sticker or voice note. kind is "text",
    "sticker" or "audio"; media is the webhook's sticker or audio object.
    phone_number_id is the business number that received the message, so
    the reply goes out from that same number.

    wa_id is the sender's phone number when Meta includes it. Meta leaves
    the phone number out for people who use a WhatsApp username and haven't
    been in touch in the last 30 days; then wa_id is their business-scoped
    user ID (BSUID, e.g. "RW.1234..."), which replies can be sent to as well.
    """
    try:
        entry = payload["entry"][0]
        change = entry["changes"][0]
        value = change["value"]

        if "messages" not in value:
            return None

        message = value["messages"][0]
        kind = message.get("type")
        if kind not in ("text", "sticker", "audio"):
            return None

        contact = (value.get("contacts") or [{}])[0]
        wa_id = (
            message.get("from")
            or contact.get("wa_id")
            or message.get("from_user_id")
            or contact.get("user_id")
        )
        if not wa_id:
            print("[whatsapp] ignored: message with no sender ID", flush=True)
            return None

        media = message[kind] if kind != "text" else None
        text = message["text"]["body"] if kind == "text" else ""
        wa_message_id = message["id"]
        phone_number_id = value.get("metadata", {}).get("phone_number_id")
        name = contact.get("profile", {}).get("name")

        return {
            "wa_id": wa_id,
            "name": name,
            "kind": kind,
            "text": text,
            "media": media,
            "wa_message_id": wa_message_id,
            "phone_number_id": phone_number_id,
        }
    except (KeyError, IndexError, TypeError) as exc:
        print(f"[whatsapp] ignored: could not read message, missing {exc!r}", flush=True)
        return None


def describe_ignored(payload: dict) -> str:
    """
    Say in one short line what a webhook that isn't a text message was:
    a delivery status (with Meta's error, if the send failed), another
    kind of message (image, sticker, reaction...), or another event.
    """
    try:
        change = payload["entry"][0]["changes"][0]
        value = change.get("value", {})
    except (KeyError, IndexError, TypeError):
        return "unreadable payload"

    if value.get("statuses"):
        st = value["statuses"][0]
        to = st.get("recipient_id", "")
        line = f"status '{st.get('status')}' for ...{to[-4:]}" if to else f"status '{st.get('status')}'"
        errors = st.get("errors") or []
        if errors:
            err = errors[0]
            detail = (err.get("error_data") or {}).get("details") or err.get("message", "")
            line += f", error {err.get('code')}: {err.get('title', '')} {detail}".rstrip()
        return line

    if value.get("messages"):
        return f"message of type '{value['messages'][0].get('type')}' (only text, stickers and voice notes are handled)"

    return f"event '{change.get('field', 'unknown')}' with no message"


def _get_agent_settings() -> dict:
    result = supabase.table("agent_settings").select("*").limit(1).execute()
    return result.data[0] if result.data else {}


def _get_contact_settings(contact_id: str) -> dict:
    result = (
        supabase.table("contact_settings")
        .select("*")
        .eq("contact_id", contact_id)
        .execute()
    )
    return result.data[0] if result.data else {}


def handle_incoming(payload: dict) -> dict:
    try:
        result = _handle_incoming(payload)
    except Exception as exc:  # background task: make the failure visible
        print(f"[whatsapp] error while handling webhook: {exc!r}", flush=True)
        traceback.print_exc()
        raise
    _learn_after(result)
    return result


def _memory_for(contact_id: str) -> str:
    """The bot's notes about this one person, or "" if there are none yet
    (or the learning tables haven't been made in Supabase)."""
    try:
        return get_memory(contact_id)
    except Exception as exc:
        print(f"[whatsapp] memory not read: {exc!r}", flush=True)
        return ""


def _learn_after(result: dict) -> None:
    """After the bot answered, update what it remembers about that person.
    Never lets a learning problem affect the reply, which has already gone."""
    if result.get("status") not in ("auto_replied", "drafted", "escalated"):
        return
    if not result.get("contact_id"):
        return
    try:
        outcome = maybe_learn(result["contact_id"])
        if outcome != "not yet":
            print(f"[whatsapp] learning: {outcome}", flush=True)
    except Exception as exc:
        print(f"[whatsapp] learning failed: {exc!r}", flush=True)


def _handle_incoming(payload: dict) -> dict:
    parsed = parse_incoming(payload)
    if not parsed:
        print(f"[whatsapp] ignored: {describe_ignored(payload)}", flush=True)
        return {"status": "ignored", "reason": "No handleable text message."}

    _log("message received", parsed["wa_id"])

    # 1. Persist contact, conversation, inbound message. A sticker is saved
    #    as "[sticker]", a voice note as "[voice note] <what they said>".
    contact = get_or_create_contact(parsed["wa_id"], parsed["name"])
    conversation = get_or_create_conversation(contact["id"])
    body = parsed["text"]
    if parsed["kind"] == "audio":
        body = _voice_note_text(parsed["media"])
    elif parsed["kind"] == "sticker":
        body = "[sticker]"
        before = get_recent_messages(conversation["id"], 3)
    inbound = save_message(
        conversation_id=conversation["id"],
        contact_id=contact["id"],
        direction="inbound",
        sender="contact",
        body=body,
        wa_message_id=parsed["wa_message_id"],
    )
    # Keep the sticker after the message is saved, so a slow download never
    # holds the message back and the texts of a burst stay in order.
    if parsed["kind"] == "sticker":
        try:
            context = " / ".join(m["body"] for m in before if m.get("body"))
            save_sticker(parsed["media"], context)
        except Exception as exc:
            _log("sticker not saved", parsed["wa_id"], str(exc)[:300])

    # 2. Wait briefly for more texts, then answer everything unanswered
    #    together. If a newer text arrived, its own run will answer.
    if REPLY_WAIT_SECONDS > 0:
        time.sleep(REPLY_WAIT_SECONDS)
    recent = get_recent_messages(conversation["id"], HISTORY_LIMIT)
    earlier, unanswered = split_unanswered(recent)
    if not unanswered or unanswered[-1].get("wa_message_id") != parsed["wa_message_id"]:
        late = arrived_while_replying(recent, parsed["wa_message_id"])
        if late is None:
            _log("waiting", parsed["wa_id"], "a newer text came in, answering them together")
            return {"status": "batched", "contact_id": contact["id"]}
        _log("late text", parsed["wa_id"], "came in while the last reply was being written")
        earlier, unanswered = late
    unanswered = [m for m in unanswered if m.get("body")]
    incoming_texts = [m["body"] for m in unanswered]
    history = history_to_turns(earlier)
    reply_to = parsed["wa_message_id"]

    # 3. Load controls.
    agent = _get_agent_settings()
    contact_settings = _get_contact_settings(contact["id"])

    reply_mode = agent.get("reply_mode", "draft")
    is_paused = agent.get("is_paused", False)
    excluded = contact_settings.get("excluded_from_auto", False)
    human_takeover = contact_settings.get("human_takeover", False)

    # 4. Control gates.
    def skip(reason: str, action: str = "skipped"):
        _log("no reply", parsed["wa_id"], reason)
        write_audit_log(
            action=action,
            decision_reason=reason,
            contact_id=contact["id"],
            message_id=inbound["id"],
        )
        return {"status": "no_reply", "reason": reason, "contact_id": contact["id"]}

    if is_paused:
        return skip("Assistant is paused globally.")
    if reply_mode == "disabled":
        return skip("Reply mode is disabled.")
    if excluded:
        return skip("Contact is excluded from automatic replies.")
    if human_takeover:
        return skip("Human takeover active for this contact.")

    # 5. Run the brain on the whole burst, with the earlier chat.
    answering_sticker = bool(unanswered) and unanswered[-1].get("body") == "[sticker]"
    sticker_options = _sticker_options(
        recent, answering_sticker,
        (parsed.get("media") or {}).get("sha256") if parsed["kind"] == "sticker" else None)
    _log("thinking", parsed["wa_id"], f"{len(incoming_texts)} message(s) to answer")
    started = time.monotonic()
    decision = process_message(
        incoming_texts, history,
        stickers=[{"label": k, "context": v.get("context") or ""}
                  for k, v in sticker_options.items()],
        memory=_memory_for(contact["id"]),
    )

    _log("decided", parsed["wa_id"],
         f"{decision['action']}, {len(decision.get('replies') or [])} text(s)"
         + (f", sticker {decision['sticker']}" if decision.get("sticker") else "")
         + f", {time.monotonic() - started:.1f}s")

    # If they sent another text while the model was thinking, drop this
    # answer: the newer text's own run answers the whole burst together.
    if _newest_inbound_id(conversation["id"]) != parsed["wa_message_id"]:
        _log("waiting", parsed["wa_id"], "a newer text came in while thinking, answering them together")
        return {"status": "batched", "contact_id": contact["id"]}

    # 6. Escalation path.
    if decision["action"] == "escalate":
        supabase.table("escalation_queue").insert({
            "message_id": inbound["id"],
            "contact_id": contact["id"],
            "reason": decision["reason"],
            "status": "pending",
        }).execute()

        save_message(
            conversation_id=conversation["id"],
            contact_id=contact["id"],
            direction="outbound",
            sender="ai",
            body=ESCALATION_ACKNOWLEDGEMENT,
        )
        send_result = send_text_message(
            parsed["wa_id"], ESCALATION_ACKNOWLEDGEMENT, parsed["phone_number_id"],
            reply_to=reply_to,
        )
        _log("escalated", parsed["wa_id"], decision["reason"])
        if not send_result.get("sent"):
            _log("send failed", parsed["wa_id"], send_result.get("reason", ""))
        forward_to_owner(parsed, incoming_texts, decision["reason"])
        write_audit_log(
            action="escalated",
            decision_reason=decision["reason"],
            contact_id=contact["id"],
            message_id=inbound["id"],
            metadata={
                "matched_knowledge": decision["matched_knowledge"],
                "send_result": send_result,
            },
        )
        return {
            "status": "escalated",
            "reply_text": ESCALATION_ACKNOWLEDGEMENT,
            "would_send": True,
            "send_result": send_result,
            "reason": decision["reason"],
            "contact_id": contact["id"],
        }

    # 7. Reply path.
    reply_text = decision["reply_text"]

    if reply_mode == "draft":
        _log("draft saved", parsed["wa_id"], "draft mode, waiting for approval")
        save_message(
            conversation_id=conversation["id"],
            contact_id=contact["id"],
            direction="outbound",
            sender="ai",
            body=reply_text,
            status="draft",
        )
        write_audit_log(
            action="drafted",
            decision_reason="Draft mode: reply saved for approval.",
            contact_id=contact["id"],
            message_id=inbound["id"],
            metadata={"matched_knowledge": decision["matched_knowledge"]},
        )
        return {
            "status": "drafted",
            "reply_text": reply_text,
            "would_send": False,
            "reason": "Draft mode — awaiting approval.",
            "contact_id": contact["id"],
        }

    # automatic: send each reply quoting the text it answers, in order.
    if "replies" in decision:
        replies = decision["replies"]
    else:
        replies = [{"reply_to": len(unanswered), "text": reply_text}]
    send_results, outbound = [], None
    for i, reply in enumerate(replies):
        if i > 0 and REPLY_GAP_SECONDS > 0:
            time.sleep(REPLY_GAP_SECONDS)  # keeps the replies in order
        answered = unanswered[min(max(reply["reply_to"], 1), len(unanswered)) - 1]
        outbound = save_message(
            conversation_id=conversation["id"],
            contact_id=contact["id"],
            direction="outbound",
            sender="ai",
            body=reply["text"],
        )
        result = send_text_message(
            parsed["wa_id"], reply["text"], parsed["phone_number_id"],
            reply_to=answered.get("wa_message_id"),
        )
        send_results.append(result)
        if result.get("sent"):
            _log("replied", parsed["wa_id"])
        else:
            _log("send failed", parsed["wa_id"], result.get("reason", ""))
    label = decision.get("sticker")
    if answering_sticker and not label:
        label = _closest_sticker(sticker_options, recent)
    chosen = sticker_options.get(label or "")
    if chosen:
        try:
            if send_results and REPLY_GAP_SECONDS > 0:
                time.sleep(REPLY_GAP_SECONDS)
            media_id = media_id_for(chosen["id"], parsed["phone_number_id"])
            result = send_sticker_message(parsed["wa_id"], media_id, parsed["phone_number_id"])
        except Exception as exc:
            result = {"sent": False, "reason": f"sticker: {exc}"}
        send_results.append(result)
        if result.get("sent"):
            outbound = save_message(
                conversation_id=conversation["id"],
                contact_id=contact["id"],
                direction="outbound",
                sender="ai",
                body="[sticker]",
            )
            _log("sent a sticker", parsed["wa_id"])
        else:
            _log("sticker failed", parsed["wa_id"], result.get("reason", ""))
    send_result = {
        "sent": bool(send_results) and all(r.get("sent") for r in send_results),
        "results": send_results,
    }
    write_audit_log(
        action="auto_replied",
        decision_reason=decision["reason"],
        contact_id=contact["id"],
        message_id=inbound["id"],
        metadata={
            "matched_knowledge": decision["matched_knowledge"],
            "send_result": send_result,
        },
    )
    return {
        "status": "auto_replied",
        "reply_text": reply_text,
        "replies": replies,
        "would_send": True,
        "send_result": send_result,
        "outbound_id": outbound["id"] if outbound else None,
        "reason": decision["reason"],
        "contact_id": contact["id"],
    }
